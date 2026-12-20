"""Allocate once per company, item and stock UOM."""

from collections import defaultdict
from datetime import date
from math import ceil, floor


def allocate(positions):
	positions = list(positions)
	groups = defaultdict(list)
	seen = set()
	for p in positions:
		key = (p["company"], p["item_code"], p["warehouse"])
		if key in seen:
			raise ValueError("Duplicate position")
		seen.add(key)
		if p["eligible"] and p["stock_uom"] and p["shortage_qty"] is not None:
			groups[(*key[:2], p["stock_uom"])].append(p)

	moves, purchases = [], []
	for (company, item, uom), rows in sorted(groups.items()):
		base = dict(company=company, item_code=item, stock_uom=uom)
		whole = any(p.get("must_be_whole_number") for p in rows)
		donors = {}
		for p in rows:
			if p.get("can_donate", True) and p["excess_qty"] and not p["shortage_qty"]:
				qty = p["excess_qty"]
				donors[p["warehouse"]] = floor(qty) if whole else qty
		order = sorted(donors, key=lambda w: (-donors[w], w))
		for p in sorted(rows, key=_priority):
			if not p.get("can_receive", True):
				continue
			need = ceil(p["shortage_qty"]) if whole else p["shortage_qty"]
			for source in order:
				if need <= 0:
					break
				qty = min(donors[source], need)
				if qty > 0:
					moves.append(dict(base, source=source, target=p["warehouse"], qty=qty))
					donors[source] -= qty
					need -= qty
			if need > 0:
				purchases.append(dict(base, warehouse=p["warehouse"], qty=need))
	verify_plan(positions, moves, purchases)
	return dict(transfers=moves, procurement=purchases)


def _priority(p):
	return (p["risk"] != "critical", p["stockout_date"] or date.max, -p["shortage_qty"], p["warehouse"])


def verify_plan(positions, moves, purchases):
	"""Reconcile each eligible destination, including those covered entirely by transfers."""
	from math import isclose, isfinite

	def key(row, warehouse):
		return row["company"], row["item_code"], row["stock_uom"], warehouse

	index = {key(p, p["warehouse"]): p for p in positions}
	sent, received, ordered = defaultdict(float), defaultdict(float), {}
	routes = set()
	for line in (*moves, *purchases):
		target = key(line, line.get("target", line.get("warehouse")))
		p = index.get(target)
		qty = line["qty"]
		if not p or not p["eligible"] or not p.get("can_receive", True) or not p["stock_uom"]:
			raise ValueError("Invalid recommendation destination")
		if not isfinite(qty) or qty <= 0 or (p.get("must_be_whole_number") and qty != floor(qty)):
			raise ValueError("Invalid recommendation quantity")
		if "source" in line:
			source = key(line, line["source"])
			donor = index.get(source)
			if not donor or not donor["eligible"] or not donor.get("can_donate", True) or donor["shortage_qty"]:
				raise ValueError("Invalid transfer donor")
			if source == target or (source, target) in routes:
				raise ValueError("Duplicate or self transfer")
			routes.add((source, target))
			sent[source] += qty
			received[target] += qty
			if sent[source] > donor["excess_qty"] + 1e-6:
				raise ValueError("Donor capacity exceeded")
		else:
			if target in ordered:
				raise ValueError("Duplicate procurement requirement")
			ordered[target] = qty
	for k, p in index.items():
		if not p["eligible"] or not p.get("can_receive", True) or not p["stock_uom"]:
			continue
		gap = p["shortage_qty"]
		if gap is None:
			if k in received or k in ordered:
				raise ValueError("Unknown requirement")
			continue
		expected = ceil(gap) if p.get("must_be_whole_number") else gap
		if not isclose(received[k] + ordered.get(k, 0), expected, rel_tol=0, abs_tol=1e-6):
			raise ValueError("Transfers and procurement do not reconcile to the warehouse requirement")
