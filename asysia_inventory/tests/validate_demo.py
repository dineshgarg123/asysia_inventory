"""Read-only ERPNext integration audit. Run via bench execute, never whitelist."""

import resource
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import ceil, floor, fsum, isclose, isfinite, sqrt
from statistics import median
from time import perf_counter

from asysia_inventory.analytics.engine import Policy, analyze
from asysia_inventory.analytics.history import day
from asysia_inventory.services.openings import openings
from asysia_inventory.services.validation_data import ledger


def key(row):
	return row["item_code"], row["warehouse"]


def total(values):
	values = list(values)
	return None if None in values else fsum(values)


def fmt(value):
	return "unknown" if value is None else f"{value:,.2f}"


class Audit:
	def __init__(self):
		self.failures = Counter()
		self.examples = defaultdict(list)
		self.checks = 0

	def check(self, label, where, actual, expected, tolerance=1e-6):
		self.checks += 1
		if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
			if isclose(actual, expected, rel_tol=0, abs_tol=tolerance):
				return
		elif actual == expected:
			return
		self.failures[label] += 1
		if len(self.examples[label]) < 2:
			self.examples[label].append(f"{where} got {actual}, expected {expected}")

	def report(self, differences, unknown):
		print(f"Checks {self.checks:,} | discrepancies {dict(self.failures) or 'none'}")
		for label, examples in self.examples.items():
			print(f"  {label} | " + " | ".join(examples))
		print("REVIEW" if self.failures or differences or unknown else "PASS")


def flow(r):
	"""Independent voucher audit; flag custom or ambiguous issues for review."""
	q, v, purpose = r["actual_qty"], r["voucher_type"], r["purpose"]
	if r["is_adjustment_entry"] or r["is_opening"] in (1, "Yes") or not q:
		return "adjustment"
	if v in ("Delivery Note", "Sales Invoice", "POS Invoice"):
		return "issue" if q < 0 else "return"
	if v == "Stock Entry":
		if (r["s_warehouse"] and r["t_warehouse"]) or purpose in (
			"Material Transfer", "Material Transfer for Manufacture", "Send to Subcontractor"
		):
			return "transfer out" if q < 0 else "transfer in"
		if r["is_return"] or purpose == "Subcontracting Return":
			return "return" if q > 0 else "supplier return"
		if purpose in ("Material Issue", "Manufacture", "Material Consumption for Manufacture",
					   "Material Receipt", "Repack", "Disassemble"):
			return "issue" if q < 0 else "receipt"
	if v in ("Purchase Receipt", "Purchase Invoice", "Subcontracting Receipt"):
		return "receipt" if q > 0 else "supplier return"
	return "adjustment"


def evidence(raw, bins, audit, company, start, end):
	prior, close, latest = {}, {}, {}
	events = defaultdict(list)
	later = []
	for r in raw:
		k, when = key(r), day(r["posting_date"])
		latest[k] = r
		if when > end:
			later.append(r["stock_value_difference"])
			continue
		close[k] = r
		if when < start:
			prior[k] = r
		else:
			events[k].append(r)

	for k in sorted(bins.keys() | latest.keys()):
		if k not in bins or k not in latest:
			audit.check("live position", k, "Bin only" if k in bins else "SLE only", "both")
			continue
		audit.check("live qty", k, bins[k]["actual_qty"], latest[k]["qty_after_transaction"])
		audit.check("live value", k, bins[k]["stock_value"], latest[k]["stock_value"], .01)
	opening = total(r["stock_value"] for r in prior.values())
	closing = total(r["stock_value"] for r in close.values())
	change = total(later)
	live = total(r["stock_value"] for r in bins.values())
	sle = total(r["stock_value"] for r in latest.values())
	print(f"Live Bin {len(bins):,} positions / {fmt(live)} | latest SLE {len(latest):,} / {fmt(sle)}"
		  f" | later postings {len(later):,} | value delta {fmt(live - sle if None not in (live, sle) else None)}")

	print(f"Opening evidence {len(prior):,} positions | value on recorded rows {fmt(opening) if prior else 'unknown'}"
		  f" | closing {fmt(closing)} | subsequent signed change {fmt(change)}")
	if None not in (closing, change, sle):
		audit.check("closing to latest value", "company", closing + change, sle, .01)
	snapshot = []
	for k, r in sorted(close.items()):
		# Current master settings are proxies. Never backdate reservations or PO balances.
		p = dict(bins.get(k, {}))
		if not p:
			audit.check("missing master context", k, False, True)
			p = dict(company=company, item_code=k[0], warehouse=k[1], stock_uom=r["stock_uom"],
					 item_disabled=True)
		p.update(actual_qty=r["qty_after_transaction"], stock_value=r["stock_value"],
				 valuation_rate=r["valuation_rate"], reserved_qty=0, reserved_stock=0,
				 reserved_qty_for_production=0, reserved_qty_for_sub_contract=0,
				 reserved_qty_for_production_plan=0, reservations_by_type={})
		snapshot.append(p)
	return prior, events, snapshot


def replay(audit, p, opening, rows, dates):
	k, h = key(p), p["history"]
	q, v = opening.get("qty_after_transaction"), opening.get("stock_value")
	if not opening and rows:
		r = rows[0]
		parts = [r[f] for f in ("qty_after_transaction", "actual_qty", "stock_value", "stock_value_difference")]
		if (r["voucher_type"] != "Stock Reconciliation" and not r["is_adjustment_entry"]
				and r["actual_qty"] and all(x is not None and isfinite(x) for x in parts)):
			before_qty, before_value = parts[0] - parts[1], parts[2] - parts[3]
			if abs(before_qty) >= 1e-9 or abs(before_value) <= .01:
				q, v = before_qty, before_value
				audit.check("reconstruction provenance", k, h["opening_source"], "reconstructed")
	audit.check("opening qty", k, h["opening_qty"], q)
	audit.check("opening value", k, h["opening_value"], v, .01)
	audit.check("calendar length", k, len(h["daily"]), len(dates))
	by_date = defaultdict(list)
	for r in rows:
		by_date[day(r["posting_date"])].append(r)
	quantities, values, demand, costs, returns, credits = [], [], [], [], [], []
	for d, out in zip(dates, h["daily"], strict=False):
		issues, transfers = [], []
		for r in by_date.get(d, ()):
			delta, qty = r["stock_value_difference"], r["actual_qty"]
			if q is not None and r["voucher_type"] != "Stock Reconciliation":
				audit.check("SLE qty continuity", r["name"], r["qty_after_transaction"], q + qty)
			if v is not None and delta is not None:
				audit.check("SLE value continuity", r["name"], r["stock_value"], v + delta, .01)
			q, v = r["qty_after_transaction"], r["stock_value"]
			match flow(r):
				case "transfer in" | "transfer out":
					transfers.append(qty)
				case "issue":
					issues.append(-qty)
					costs.append(None if delta is None else -delta)
				case "return":
					returns.append(qty)
					credits.append(delta)
		quantities.append(q)
		values.append(v)
		demand.append(fsum(issues))
		audit.check("calendar date", k, out["date"], d)
		audit.check("daily qty", (k, d), out["qty"], q)
		audit.check("daily value", (k, d), out["value"], v, .01)
		audit.check("daily transfers", (k, d), out["transfer"], fsum(transfers))
		audit.check("daily consumption", (k, d), out["consumption"], demand[-1])
	gross, credit = total(costs), total(credits)
	net = None if None in (gross, credit) else gross - credit
	avg = None if None in values else fsum(values) / len(dates)
	metrics = dict(gross_qty=fsum(demand), net_qty=fsum(demand) - fsum(returns), gross_value=gross,
				   net_value=net, average_value=avg,
				   average_qty=None if None in quantities else fsum(quantities) / len(dates))
	for name, expected in metrics.items():
		audit.check(name, k, h[name], expected, .01 if "value" in name else 1e-6)
	return demand, gross, net, avg


def check_metrics(audit, p, source, dates, demand, net, avg, policy):
	k, n = key(p), len(dates)
	rate = fsum(demand) / n
	active = [d for d, q in zip(dates, demand, strict=False) if q]
	frequency = len(active) / n
	cv = sqrt(fsum((q - rate) ** 2 for q in demand) / n) / rate if rate else None
	xyz = "N" if not rate else "X" if cv <= policy.x else "Y" if cv <= policy.y else "Z"
	age = (dates[-1] - active[-1]).days if active else n
	activity = "active" if active else "insufficient history"
	if age >= policy.slow_days:
		activity = "nonmoving" if age >= policy.idle_days else "slow"
	ratio = net / avg if avg and avg > 0 and net is not None and net >= 0 else None
	q, price = source["actual_qty"], source["valuation_rate"]
	safety, lead = max(0, source.get("safety_stock") or 0), max(0, source.get("lead_time_days") or 0)
	target = safety + rate * max(lead, policy.target_days, policy.review_days)
	excess = max(0, q - target) if q is not None else None
	adi = n / len(active) if active else None
	cv2 = None
	pattern = "insufficient history" if active else "no demand"
	if len(active) > 1:
		size = fsum(demand) / len(active)
		cv2 = fsum((x - size) ** 2 for x in demand if x) / (len(active) * size ** 2)
		pattern = {
			(False, False): "smooth", (False, True): "erratic",
			(True, False): "intermittent", (True, True): "lumpy",
		}[adi >= policy.adi_limit, cv2 >= policy.cv2_limit]
	if any(source.get(flag) for flag in ("item_disabled", "warehouse_disabled", "is_wip", "is_rejected_warehouse")):
		audit.check("protected warehouse", k, p["can_receive"] or p["can_donate"], False)
	audit.check("UOM rule", k, p["must_be_whole_number"], bool(source.get("must_be_whole_number")))
	expected = dict(
		adi=adi, positive_cv_squared=cv2, demand_pattern=pattern,
		xyz=xyz, cv=cv, frequency=frequency, intermittent=0 < frequency < policy.intermittent_below,
		turnover=ratio, annual_turnover=None if ratio is None else ratio * policy.year_days / n,
		days_inventory=n / ratio if ratio else None, activity=activity, inactive_days_observed=age,
		coverage_days=max(0, q) / rate if rate and q is not None else None,
		target_qty=target, excess_qty=excess, available_qty=q,
		excess_value=None if excess is None or price is None or price < 0 else excess * price,
	)
	if q is None:
		expected.update(risk="unknown", shortage_qty=None, stockout_date=None)
	else:
		horizon = ceil(max(lead, policy.review_days))
		gap = max(0, safety + rate * horizon - q)
		offset = None
		if q < 0 or rate:
			offset = 0 if q <= 0 else ceil(q / rate)
		due = None
		if offset is not None and offset <= (date.max - dates[-1]).days:
			due = dates[-1] + timedelta(days=offset)
		level = "high" if gap else "low" if rate else "no demand"
		if offset is not None and offset <= horizon:
			level = "critical"
		expected.update(risk=level, shortage_qty=gap, stockout_date=due)
	for name, value in expected.items():
		audit.check(name, k, p[name], value, .01 if name == "excess_value" else 1e-6)


def check_abc(audit, positions, costs, policy):
	groups = defaultdict(dict)
	items = defaultdict(list)
	for (item, warehouse), cost in costs.items():
		items[item].append(cost)
		groups[warehouse][item] = cost
	groups[None] = {i: None if any(v is None or v < 0 for v in vs) else fsum(vs) for i, vs in items.items()}
	labels = {}
	for warehouse, values in groups.items():
		positive = sorted(((-v, i) for i, v in values.items() if v and v > 0))
		base = fsum(-v for v, _ in positive)
		prior = 0
		for neg, item in positive:
			labels[item, warehouse] = "A" if prior < policy.a * base else "B" if prior < policy.b * base else "C"
			prior -= neg
	for k, p in positions.items():
		for w, field in ((None, "abc_company"), (k[1], "abc_warehouse")):
			audit.check(field, k, p[field], labels.get((k[0], w), "N" if groups[w][k[0]] == 0 else None))


def check_plans(audit, result, positions):
	sent, received, buy, free = Counter(), Counter(), Counter(), Counter()
	for m in result["transfers"] + result["procurement"]:
		q = m["qty"]
		target = m["item_code"], m.get("target", m.get("warehouse"))
		keys = [target]
		if "source" in m:
			source = m["item_code"], m["source"]
			keys.append(source)
			audit.check("distinct warehouses", target, target != source, True)
			sent[source] += q
			received[target] += q
		else:
			buy[target] += q
		if positions.get(target, {}).get("must_be_whole_number"):
			audit.check("integer UOM", target, float(q).is_integer(), True)
		audit.check("positive quantity", target, isfinite(q) and q > 0, True)
		for k in keys:
			p = positions.get(k)
			valid = bool(p and p["eligible"] and p["company"] == m["company"] and
						 p["stock_uom"] and p["stock_uom"] == m["stock_uom"])
			audit.check("valid recommendation", k, valid, True)

	for k, p in positions.items():
		if not p["eligible"] or not p["stock_uom"] or p["shortage_qty"] is None:
			audit.check("excluded position", k, sent[k] + received[k] + buy[k], 0)
			continue
		limit = 0
		if p.get("can_donate", True) and not p["shortage_qty"]:
			limit = max(0, p["available_qty"] - p["target_qty"])
		need = p["shortage_qty"] if p.get("can_receive", True) else 0
		if p.get("must_be_whole_number"):
			limit, need = floor(limit), ceil(need)
		audit.check("donor overallocated", k, max(0, sent[k] - limit), 0)
		audit.check("shortage coverage", k, received[k] + buy[k], need)
		free[k[0], p["stock_uom"]] += max(0, limit - sent[k])
	for k, qty in buy.items():
		if k in positions:
			audit.check("unused transfer before buy", k, min(qty, free[k[0], positions[k]["stock_uom"]]), 0)


def issue_groups(rows):
	groups = defaultdict(list)
	for r in rows:
		if flow(r) == "issue" and r["stock_value_difference"] is not None:
			groups[r["purpose"] or r["voucher_type"]].append(r["stock_value_difference"])
	return groups


def references(events, snapshot, positions, dates, audit, reference):
	rows = [r for group in events.values() for r in group]
	flows, pairs = defaultdict(list), defaultdict(list)
	for r in rows:
		kind = flow(r)
		delta = r["stock_value_difference"]
		flows[kind].append(delta)
		if kind.startswith("transfer"):
			pairs[r["voucher_no"], r["item_code"]].append(delta)
	for k, deltas in pairs.items():
		audit.check("transfer value imbalance", k, total(deltas), 0, .01)
	hist = [p["history"] for p in positions.values()]
	out = total(flows["transfer out"])
	actual = {
		"items": len({r["item_code"] for r in snapshot}), "positions": len(snapshot),
		"entries": len(rows), "days": len(dates),
		"warehouses": len({r["warehouse"] for r in snapshot if (r["actual_qty"] or 0) > 0}),
		"closing": total(r["stock_value"] for r in snapshot),
		"gross": total(h["gross_value"] for h in hist),
		"transfer out": -out if out is not None else None, "transfer in": total(flows["transfer in"]),
	}
	differences = 0
	if reference:
		print("Reference comparison | observed | reference | difference")
		for field, ref in reference.items():
			v = actual[field]
			diff = None if v is None else v - ref
			mismatch = diff is None or abs(diff) > .01
			differences += mismatch
			print(f" {'!' if mismatch else ' '} {field:13} {fmt(v):>16} {fmt(ref):>16} {fmt(diff):>16}")
	else:
		print("Reference comparison omitted; supply expected values to compare an external snapshot.")
	print(f"Net consumption {fmt(total(h['net_value'] for h in hist))} | returns {fmt(total(flows['return']))}"
		  f" | first/last posting {min((day(r['posting_date']) for r in rows), default=None)}"
		  f" / {max((day(r['posting_date']) for r in rows), default=None)}")
	if differences or audit.failures:
		print("Largest issue cost groups", Counter({
			group: -fsum(values) for group, values in issue_groups(rows).items()
		}).most_common(5))
		print("Voucher counts", dict(Counter(r["purpose"] or r["voucher_type"] for r in rows)))
		print("Signed ledger changes", {f: fmt(total(v)) for f, v in flows.items()})
	return differences


def summarize(result):
	rows = result["positions"]
	company = {p["item_code"]: p["abc_company"] for p in rows}
	print("ABC company (items)", dict(Counter(company.values())))
	for field in ("abc_warehouse", "xyz", "activity", "risk"):
		print(field, "(positions)", dict(Counter(p[field] for p in rows)))
	print("Opening sources", dict(Counter(p["history"]["opening_source"] for p in rows)))
	print("ADI / positive-size CV²", dict(Counter(p["demand_pattern"] for p in rows)))
	z = [p for p in rows if p["xyz"] == "Z"]
	sparse = sum(p["frequency"] < .5 for p in z)
	print(f"Z explained by zero days alone {sparse}/{len(z)} | also requires size variation {len(z) - sparse}")
	if z:
		print("Median Z demand days", median(p["history"]["demand_days"] for p in z),
			  "| median ADI", fmt(median(p["adi"] for p in z)))
	print("Blocked positions", sum(not p["eligible"] for p in rows),
		  "| whole UOM positions", sum(p["must_be_whole_number"] for p in rows))
	print("Intermittent", sum(p["intermittent"] for p in rows),
		  "| excess positions", sum((p["excess_qty"] or 0) > 0 for p in rows),
		  "| known excess value", fmt(fsum(p["excess_value"] for p in rows if p["excess_value"] is not None)),
		  "| unvalued", sum(p["excess_value"] is None for p in rows))
	for field in ("turnover", "annual_turnover", "days_inventory", "coverage_days"):
		vs = [p[field] for p in rows if p[field] is not None]
		print(f"{field} median {fmt(median(vs) if vs else None)} | defined {len(vs)}/{len(rows)}")
	print(f"Transfers {len(result['transfers'])} | residual purchases {len(result['procurement'])}")
	risks = sorted((p for p in rows if p["risk"] in ("critical", "high")),
				   key=lambda p: (p["stockout_date"] or date.max, -p["shortage_qty"]))
	for p in risks[:3]:
		print(f"  {p['risk']} {key(p)} | depletion {p['stockout_date']} | gap {p['shortage_qty']:.4g}"
			  f" {p['stock_uom']} | {p['action']}")
	for m in result["transfers"][:3]:
		print(f"  Move {m['item_code']} {m['qty']:.4g} {m['stock_uom']} {m['source']} -> {m['target']}")
	for m in result["procurement"][:3]:
		print(f"  Buy {m['item_code']} {m['qty']:.4g} {m['stock_uom']} for {m['warehouse']}")


def run(company, start, end, reference=None):
	"""Audit a company and inclusive window using only SELECT queries."""
	if not isinstance(company, str) or not company.strip():
		raise ValueError("company must be a non-empty company name")
	if isinstance(start, str):
		start = date.fromisoformat(start)
	if isinstance(end, str):
		end = date.fromisoformat(end)
	if not isinstance(start, date) or not isinstance(end, date) or start > end:
		raise ValueError("start and end must be valid dates with start no later than end")
	if reference is None:
		reference = {}
	if not isinstance(reference, dict):
		raise TypeError("reference must be a mapping of metric names to expected values")
	valid_reference_fields = {"items", "positions", "entries", "days", "warehouses", "closing", "gross",
						  "transfer out", "transfer in"}
	unknown = set(reference) - valid_reference_fields
	if unknown:
		raise ValueError(f"unsupported reference metrics: {', '.join(sorted(unknown))}")
	if any(not isinstance(value, (int, float)) or not isfinite(value) for value in reference.values()):
		raise ValueError("reference values must be finite numbers")
	from asysia_inventory.services.inventory_data import get_current_inventory, get_stock_movements
	from asysia_inventory.services.planning import reservations

	started = perf_counter()
	initial_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
	audit, policy = Audit(), Policy()
	dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
	print(f"{company} | {start} through {end} | historical SLE snapshot")
	print("Current item settings, no historical reservations or scheduled receipts assumed.")
	live = get_current_inventory(company)
	bins = {key(r): r for r in live}
	audit.check("unique Bins", company, len(bins), len(live))
	hard = reservations(company)
	for k in sorted(bins.keys() | hard.keys()):
		audit.check("live SRE vs Bin", k, bins.get(k, {}).get("reserved_stock"), fsum(hard.get(k, {}).values()))
		if k in bins:
			audit.check("UOM metadata", k, bins[k]["must_be_whole_number"] is not None, True)
	print("Live positions with outstanding reservations", len(hard))
	balances = openings(company, start)
	movements = get_stock_movements(company, start, end)
	raw = ledger(company)
	loaded = perf_counter()
	prior, events, snapshot = evidence(raw, bins, audit, company, start, end)
	audit.check("opening row count", company, len(balances), len(prior))
	opening_keys = {key(r) for r in balances}
	for k in sorted(opening_keys ^ prior.keys()):
		audit.check("opening position", k, k in opening_keys, k in prior)
	expected_ids = Counter(r["name"] for rows in events.values() for r in rows)
	got_ids = Counter(r["name"] for r in movements)
	for name in sorted(expected_ids.keys() | got_ids.keys()):
		audit.check("extracted SLE count", name, got_ids[name], expected_ids[name])
	before = perf_counter()
	result = analyze(start, end, snapshot, balances, movements, policy=policy)
	after = perf_counter()
	positions = {key(p): p for p in result["positions"]}
	audit.check("engine positions", company, len(positions), len(snapshot))
	costs = {}
	for source in snapshot:
		k = key(source)
		if k not in positions:
			audit.check("missing position", k, False, True)
			continue
		p = positions[k]
		demand, costs[k], net, avg = replay(audit, p, prior.get(k, {}), events[k], dates)
		check_metrics(audit, p, source, dates, demand, net, avg, policy)
	check_abc(audit, positions, costs, policy)
	check_plans(audit, result, positions)
	differences = references(events, snapshot, positions, dates, audit, reference)
	missing = Counter()
	for p in positions.values():
		h = p["history"]
		for field in ("opening_qty", "opening_value", "average_qty", "average_value"):
			missing[field] += h[field] is None
		for field in ("qty", "value"):
			missing["closing_" + field] += h["daily"][-1][field] is None
	print("Unknown historical balances (positions)", dict(missing))
	if missing["opening_qty"] or missing["opening_value"]:
		print("Some openings cannot be reconstructed. First recorded closes remain usable.")
		print("First posting dates for positions without prior SLE",
			  Counter(day(v[0]["posting_date"]) for k, v in events.items() if k not in prior and v).most_common(3))
	summarize(result)
	audit.report(differences, sum(missing.values()))
	peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
	print(f"Elapsed {perf_counter() - started:.3f}s | extraction incl. audit SQL {loaded - started:.3f}s"
		  f" | engine {after - before:.3f}s | Linux process peak RSS {peak / 1024:.1f} MiB"
		  f" | peak increase {(peak - initial_peak) / 1024:.1f} MiB")
