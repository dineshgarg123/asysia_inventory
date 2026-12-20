"""Desk-only orchestration. Filter every input before calculating or ranking."""

from collections import defaultdict
from datetime import date
from math import isfinite

from asysia_inventory.analytics.configuration import settings_policy
from asysia_inventory.analytics.engine import analyze
from asysia_inventory.analytics.recommendations import explain
from asysia_inventory.analytics.xyz import strategy

from .compatibility import item_filters, reservation_fields

PAGE = "asysia-inventory"
SETTINGS = "ASYSIA Inventory Settings"
ROLES = {"Stock User", "Stock Manager", "System Manager"}
MAX_DAYS = 366
MAX_POSITION_DAYS = 1_000_000
MAX_POSITIONS = 10000
MAX_MOVEMENTS = 250000

# SQL enrichment bypasses field permissions. Fail closed if valuation or demand
# evidence is restricted instead of leaking it through a derived metric.
REQUIRED_FIELDS = {
	"Company": "default_currency",
	"UOM": "must_be_whole_number",
	"Bin": "item_code warehouse actual_qty stock_value valuation_rate reserved_qty reserved_stock reserved_qty_for_production "
		   "reserved_qty_for_production_plan reserved_qty_for_sub_contract",
	"Stock Ledger Entry": "item_code warehouse actual_qty stock_value stock_value_difference "
						  "qty_after_transaction valuation_rate posting_date voucher_type voucher_no "
						  "company voucher_detail_no is_adjustment_entry posting_time posting_datetime stock_uom",
	"Item": "is_stock_item item_name item_group stock_uom safety_stock lead_time_days disabled",
	"Warehouse": "company is_group disabled is_rejected_warehouse warehouse_name warehouse_type",
}


def _readable(frappe, doctype, fields, parent=None):
	meta = frappe.get_meta(doctype)
	return set(fields.split()) <= set(meta.get_permitted_fieldnames(parenttype=parent, permission_type="read"))


def _key(row):
	return row["item_code"], row["warehouse"]


def _deny(frappe):
	frappe.throw(frappe._("You do not have access to this inventory selection."), frappe.PermissionError)


def _validate(frappe, company, start, end, today, warehouse, group, item):
	for value in (company, warehouse, group, item):
		if value is not None and (
			not isinstance(value, str) or not value.strip() or len(value) > 140
			or any(ord(char) < 32 or ord(char) == 127 for char in value)
		):
			frappe.throw(frappe._("Invalid inventory filter."))
	try:
		first, last = date.fromisoformat(start), date.fromisoformat(end)
		valid = first.isoformat() == start and last.isoformat() == end
	except (TypeError, ValueError):
		valid = False
	if not company or not valid or not first <= last <= today or (last - first).days >= MAX_DAYS:
		frappe.throw(frappe._("Choose a company and up to 366 calendar days ending no later than today."))
	return first, last


def _list(frappe, doctype, filters, fields=("name",)):
	# Frappe applies User Permissions, shares, ownership and permission query hooks.
	return frappe.get_list(doctype, filters=filters, fields=list(fields), limit_page_length=0)


def _controller_check(frappe, doctype):
	# A permission-query hook alone cannot enforce a custom document veto.
	hooks = frappe.get_hooks("has_permission") or {}
	return bool(hooks.get(doctype) or hooks.get("*"))


def _permitted(frappe, doctype, names):
	return {name for name in set(names) if name and frappe.has_permission(doctype, "read", doc=name)}


def _allowed(frappe, doctype, names):
	unique = sorted({name for name in names if name})
	allowed = set()
	for i in range(0, len(unique), 1000):
		rows = _list(frappe, doctype, {"name": ["in", unique[i:i + 1000]]})
		allowed.update(r["name"] for r in rows)
	# SLEs can number in the hundreds of thousands. The permission-aware list
	# already checks user rules, shares and ownership. Honor custom vetoes too.
	if doctype == "Stock Ledger Entry" and not _controller_check(frappe, doctype):
		return allowed
	return _permitted(frappe, doctype, allowed)


def _scope(frappe, company, warehouse, group, item):
	companies = _list(frappe, "Company", {"name": company}, ("name", "default_currency"))
	if not companies or companies[0]["name"] != company or not companies[0].get("default_currency"):
		_deny(frappe)
	if not frappe.has_permission("Company", "read", doc=company):
		_deny(frappe)
	wfilters = dict(company=company, is_group=0)
	if warehouse:
		wfilters["name"] = warehouse
	locations = {r["name"] for r in _list(frappe, "Warehouse", wfilters, ("name", "company"))
				 if r["company"] == company and (not warehouse or r["name"] == warehouse)}
	if warehouse and (warehouse not in locations or not frappe.has_permission("Warehouse", "read", doc=warehouse)):
		_deny(frappe)
	groups = {r["name"] for r in _list(frappe, "Item Group", {"name": group} if group else {})}
	if group and (group not in groups or not frappe.has_permission("Item Group", "read", doc=group)):
		_deny(frappe)
	ifilters = dict(is_stock_item=1)
	if item:
		ifilters["name"] = item
	if group:
		ifilters["item_group"] = group
	ifilters = item_filters(frappe, ifilters, company)
	items = {r["name"]: r["item_group"] for r in _list(frappe, "Item", ifilters, ("name", "item_group"))
			 if r.get("item_group") in groups and (not group or r["item_group"] == group)
			 and (not item or r["name"] == item)}
	if item and (item not in items or not frappe.has_permission("Item", "read", doc=item)):
		_deny(frappe)
	keys = set()
	if locations and items:
		filters = {"warehouse": ["in", sorted(locations)]}
		if item:
			filters["item_code"] = item
		check_bins = _controller_check(frappe, "Bin")
		for r in _list(frappe, "Bin", filters, ("name", "item_code", "warehouse")):
			if r["warehouse"] not in locations or r["item_code"] not in items:
				continue
			if check_bins and not frappe.has_permission("Bin", "read", doc=r["name"]):
				continue
			keys.add(_key(r))
		warehouses = _permitted(frappe, "Warehouse", (w for _, w in keys))
		groups = _permitted(frappe, "Item Group", (items[i] for i, _ in keys))
		visible = _permitted(frappe, "Item", (i for i, _ in keys if items[i] in groups))
		keys = {(i, w) for i, w in keys if i in visible and w in warehouses}
	return companies[0]["default_currency"], keys


def _live(frappe, company, warehouse, item, bins, warnings):
	from .supply import incoming_orders

	hard = defaultdict(lambda: defaultdict(float))
	fields = reservation_fields(frappe)
	if frappe.has_permission("Stock Reservation Entry", "read") and _readable(
		frappe, "Stock Reservation Entry", " ".join(fields)
	):
		check_reservations = _controller_check(frappe, "Stock Reservation Entry")
		for r in _list(frappe, "Stock Reservation Entry", dict(company=company, docstatus=1), ("name", *fields)):
			if check_reservations and not frappe.has_permission("Stock Reservation Entry", "read", doc=r["name"]):
				continue
			if not all(k in r for k in fields):
				_deny(frappe)
			if _key(r) in bins:
				used = sum(r[k] or 0 for k in fields[4:])
				hard[_key(r)][r["voucher_type"]] += max(0, (r["reserved_qty"] or 0) - used)
	else:
		warnings.append("Reservation details unavailable. Unverified reserved positions are excluded.")
	for k, p in bins.items():
		p["reservations_by_type"] = hard[k]
	po_fields = "item_code warehouse schedule_date qty received_qty conversion_factor delivered_by_supplier"
	if (not frappe.has_permission("Purchase Order", "read")
			or not _readable(frappe, "Purchase Order", "company status")
			or not _readable(frappe, "Purchase Order Item", po_fields, "Purchase Order")):
		warnings.append("Purchase orders unavailable. Forecast excludes incoming supply.")
		return []
	orders = [r for r in incoming_orders(company, warehouse, item, positions=bins) if _key(r) in bins]
	visible = _allowed(frappe, "Purchase Order", (r["purchase_order"] for r in orders))
	return [r for r in orders if r["purchase_order"] in visible]


def _purchase_costs(frappe, company, movements, bins):
	"""Use the latest verified inbound purchase in chronological ledger order."""
	receipts = defaultdict(list)
	lines = defaultdict(list)
	evidence, costs = {}, {}
	for r in movements:
		if (_key(r) in bins and r["voucher_type"] in ("Purchase Receipt", "Purchase Invoice")
				and r.get("voucher_no") and r["actual_qty"] > 0 and not r.get("is_adjustment_entry")):
			receipts[r["voucher_type"]].append(r)
			evidence[r["item_code"], bins[_key(r)]["stock_uom"]] = "No verified positive net rate"

	for doc, entries in receipts.items():
		fields = "item_code warehouse stock_uom base_net_rate conversion_factor"
		parent_fields = "company is_return" + (" update_stock" if doc == "Purchase Invoice" else "")
		if (not frappe.has_permission(doc, "read") or not _readable(frappe, doc, parent_fields)
				or not _readable(frappe, doc + " Item", fields, doc)):
			continue
		allowed = sorted(_allowed(frappe, doc, (r["voucher_no"] for r in entries)))
		line = frappe.qb.DocType(f"{doc} Item")
		parent = frappe.qb.DocType(doc)
		for i in range(0, len(allowed), 500):
			batch = set(allowed[i:i + 500])
			query = (
				frappe.qb.from_(line)
				.join(parent)
				.on(parent.name == line.parent)
				.select(line.name, line.parent, line.item_code, line.warehouse,
						line.stock_uom, line.base_net_rate, line.conversion_factor)
				.where(parent.company == company)
				.where(parent.docstatus == 1)
				.where(parent.is_return == 0)
				.where(parent.name.isin(batch))
			)
			if doc == "Purchase Invoice":
				query = query.where(parent.update_stock == 1)
			for row in query.run(as_dict=True):
				if _key(row) in bins and row["parent"] in batch:
					lines[doc, row["parent"], _key(row)].append(row)

	for r in movements:
		matches = lines.get((r["voucher_type"], r.get("voucher_no"), _key(r)))
		if not matches or r["actual_qty"] <= 0 or r.get("is_adjustment_entry") or _key(r) not in bins:
			continue
		if r.get("voucher_detail_no"):
			matches = [d for d in matches if d["name"] == r["voucher_detail_no"]]
		if len(matches) != 1 or matches[0]["stock_uom"] != bins[_key(r)]["stock_uom"]:
			continue
		line = matches[0]
		rate, factor = line["base_net_rate"], line["conversion_factor"]
		if all(x and isfinite(x) and x > 0 for x in (rate, factor)):
			price = float(rate) / float(factor)
			if isfinite(price) and price > 0:
				key = line["item_code"], line["stock_uom"]
				costs[key] = price
				evidence[key] = f'{r["voucher_type"]} · {r["posting_date"]}'
	return costs, evidence


def _snapshot(bins, balances, movements):
	# The extraction service orders movements chronologically. Never backdate a Bin.
	closes = {_key(r): r for r in balances}
	for r in movements:
		closes[_key(r)] = r
	for k in list(bins):
		if k not in closes:
			# A Bin first created later must not invent an inactive historical position.
			del bins[k]
			continue
		p, sle = bins[k], closes[k]
		p.update(actual_qty=sle.get("qty_after_transaction"), stock_value=sle.get("stock_value"),
				 valuation_rate=sle.get("valuation_rate"), reserved_qty=0, reserved_stock=0,
				 reserved_qty_for_production=0, reserved_qty_for_production_plan=0, reserved_qty_for_sub_contract=0)


def load(frappe, company, start, end, warehouse=None, item_group=None, item_code=None, *, exporting=False, period="daily"):
	from .inventory_data import get_current_inventory, get_stock_movements
	from .openings import openings

	if (not frappe.session.user or frappe.session.user == "Guest" or not ROLES.intersection(frappe.get_roles())
			or not frappe.get_doc("Page", PAGE).is_permitted()):
		_deny(frappe)
	for doctype in ("Company", "Warehouse", "Item Group", "Item", "Bin", "Stock Ledger Entry", "UOM"):
		if not frappe.has_permission(doctype, "read") or (
			doctype in REQUIRED_FIELDS and not _readable(frappe, doctype, REQUIRED_FIELDS[doctype])
		):
			_deny(frappe)
	if period not in ("daily", "weekly", "monthly"):
		frappe.throw(frappe._("Choose daily, weekly or monthly demand."))
	can_export = False
	if frappe.has_permission("Stock Ledger Entry", "export"):
		can_export = True
	if exporting and not can_export:
		_deny(frappe)
	today = date.fromisoformat(frappe.utils.today())
	first, last = _validate(frappe, company, start, end, today, warehouse, item_group, item_code)
	currency, keys = _scope(frappe, company, warehouse, item_group, item_code)
	if len(keys) > MAX_POSITIONS or len(keys) * ((last - first).days + 1) > MAX_POSITION_DAYS:
		frappe.throw(frappe._("Narrow the item, warehouse or date selection."))
	policy = settings_policy(frappe.get_single(SETTINGS))
	warnings = []
	current = last == today
	data = dict(company=company, currency=currency, start=start, end=end, current=current,
				as_of=frappe.utils.now().split(".")[0], period=period, can_export=can_export, warnings=warnings,
				positions=[], transfers=[], procurement=[], consolidated=[],
				policy=dict(coverage=policy.target_days, horizon=policy.review_days,
							critical=policy.critical_days, high=policy.high_days))
	if not keys:
		return data
	bins = {_key(r): dict(r) for r in get_current_inventory(company, warehouse, item_code, positions=keys)
			if r["company"] == company and _key(r) in keys}
	units = {row["stock_uom"] for row in bins.values() if row["stock_uom"]}
	if units != _allowed(frappe, "UOM", units):
		_deny(frappe)
	balances = [r for r in openings(company, first, warehouse, item_code, positions=bins) if _key(r) in bins]
	movements = get_stock_movements(company, first, last, warehouse, item_code,
									positions=bins, limit=MAX_MOVEMENTS + 1)
	if len(movements) > MAX_MOVEMENTS:
		frappe.throw(frappe._("Narrow the date range or select a warehouse."))
	movements = [r for r in movements if r["company"] == company and _key(r) in bins]
	# Never reconstruct an opening from a partially visible ledger.
	ids = {r["name"] for r in balances + movements}
	if ids != _allowed(frappe, "Stock Ledger Entry", ids):
		_deny(frappe)
	vouchers = {r["voucher_no"] for r in movements if r["voucher_type"] == "Stock Entry"}
	if vouchers and (
		not frappe.has_permission("Stock Entry", "read")
		or not _readable(frappe, "Stock Entry", "purpose is_opening is_return")
		or not _readable(frappe, "Stock Entry Detail", "s_warehouse t_warehouse", "Stock Entry")
		or vouchers != _allowed(frappe, "Stock Entry", vouchers)
	):
		_deny(frappe)
	incoming = []
	if current:
		incoming = _live(frappe, company, warehouse, item_code, bins, warnings)
	else:
		_snapshot(bins, balances, movements)
		if len(bins) < len(keys):
			warnings.append("Historical positions require ledger evidence on or before the end date.")
	if warehouse:
		warnings.append("Single warehouse selected. Other transfer sources are outside this analysis.")
	result = analyze(first, last, bins.values(), balances, movements, incoming, policy, period=period)
	moq_visible = _readable(frappe, "Item", "min_order_qty")
	for row in result["positions"]:
		h = row.pop("history")
		row.update({k: v for k, v in h.items() if k != "daily"})
		source = bins[_key(row)]
		row.update(
			item_name=source["item_name"], item_group=source["item_group"],
			min_order_qty=(source.get("min_order_qty") or None) if moq_visible else None,
			procurement_lead_days=row["lead_time_days"] or None,
			strategy=strategy(row["abc_warehouse"], row["xyz"]),
		)
	costs, evidence = {}, {}
	if result["transfers"] or result["procurement"]:
		costs, evidence = _purchase_costs(frappe, company, movements, bins)
	explain(result, bins, incoming, last, costs, calculated_on=today, evidence=evidence)
	overdue = sum(row["order_status"] == "Overdue" for row in result["procurement"])
	if overdue:
		warnings.append(f"{overdue} purchase recommendations have order dates before {today}.")
	if result["positions"]:
		sample = result["positions"][0]
		if sample["partial_periods"]:
			warnings.append(f'{sample["partial_periods"]} partial demand periods included without scaling')
		if sample["period_count"] < 2:
			warnings.append("Only one demand period. Variability evidence is limited.")
	if any(row["estimated_cost"] is None for row in result["procurement"]) or any(
		row["avoidance_value"] is None for row in result["transfers"]
	):
		warnings.append("Procurement estimates require a readable positive net receipt price within this period.")
	if any(row["inventory_value"] is None for row in result["transfers"]):
		warnings.append("Some transfer values are unavailable because source valuation is missing or nonpositive.")
	for label, count in (
		("positions with unknown opening balances", sum(
			p["opening_qty"] is None or p["opening_value"] is None for p in result["positions"])),
		("positions with missing closing balances", sum(
			p["stock_value"] is None or p["actual_qty"] is None for p in result["positions"])),
		("positions missing excess valuation", sum(p["excess_value"] is None for p in result["positions"])),
		("positions with unclassified ABC cost", sum(p["abc_company"] is None for p in result["positions"])),
		("positions blocked by reservation differences", sum(p["reservation_conflict"] for p in result["positions"])),
		("positions excluded from recommendations", sum(not p["eligible"] for p in result["positions"])),
		("positions with overdue or undated supply excluded", sum(
			bool(p.get("excluded_qty")) for p in result["positions"])),
	):
		if count:
			warnings.append(f"{count} {label}")
	data.update(result)
	return data
