"""Read-only bench execute check for a populated site."""

from collections import defaultdict
from datetime import timedelta
from math import ceil, isclose

from asysia_inventory.services.analysis import current


def verify(company, days=181):
	from frappe.utils import getdate, today

	if days < 1:
		raise ValueError("Positive window required")
	start = getdate(today()) - timedelta(days=days - 1)
	result = current(company, start)
	rows = result["positions"]
	if not rows:
		raise AssertionError("No current inventory to check")
	sent, received, buy = defaultdict(float), defaultdict(float), defaultdict(float)
	for move in result["transfers"]:
		sent[move["item_code"], move["source"]] += move["qty"]
		received[move["item_code"], move["target"]] += move["qty"]
	for order in result["procurement"]:
		buy[order["item_code"], order["warehouse"]] += order["qty"]

	unknown = missing_openings = 0
	errors = []
	for row in rows:
		key = row["item_code"], row["warehouse"]
		h = row["history"]
		missing_openings += h["opening_qty"] is None
		close = h["daily"][-1]
		if close["qty"] is None:
			unknown += 1
		elif not isclose(close["qty"], row["actual_qty"], abs_tol=1e-6):
			errors.append((key, "quantity"))
		if close["value"] is not None and not isclose(close["value"], row["stock_value"], abs_tol=0.01):
			errors.append((key, "value"))
		if sent[key] > row["excess_qty"] + 1e-6:
			errors.append((key, "donor overallocated"))
		need = ceil(row["shortage_qty"]) if row["must_be_whole_number"] else row["shortage_qty"]
		if row["can_receive"] and not isclose(
			received[key] + buy[key], need, abs_tol=1e-6
		):
			errors.append((key, "shortage mismatch"))
	if errors or unknown == len(rows):
		raise AssertionError(f"{len(errors)} mismatches, {unknown} unknown closes. Sample {errors[:5]}")
	return dict(positions=len(rows), unknown_closes=unknown, unknown_openings=missing_openings,
				transfers=len(result["transfers"]), purchases=len(result["procurement"]))


def procurement(company, start, end, warehouse=None, item_group=None, item_code=None):
	"""Audit a dashboard scope with the executing user's permissions."""
	from collections import Counter

	import frappe

	from asysia_inventory.services.dashboard import load

	data = load(frappe, company, start, end, warehouse, item_group, item_code)
	received = defaultdict(float)
	for move in data["transfers"]:
		received[move["item_code"], move["target"], move["stock_uom"]] += move["qty"]
	evidence = Counter()
	for line in data["procurement"]:
		key = line["item_code"], line["warehouse"], line["stock_uom"]
		gap = line["shortage_qty"]
		expected = ceil(gap) if line["must_be_whole_number"] else gap
		if not all(isclose(a, b, rel_tol=0, abs_tol=1e-6) for a, b in (
			(received[key], line["internal_qty"]),
			(expected, received[key] + line["qty"]),
			(max(0, gap - received[key]), line["residual_qty"]),
		)):
			raise AssertionError(f"Unreconciled purchase {key}")
		evidence[line["price_source"].split(" · ")[0]] += 1
	return dict(transfers=len(data["transfers"]), purchases=len(data["procurement"]),
				partial_coverage=sum(bool(p["internal_qty"]) for p in data["procurement"]),
				overdue=sum(p["order_status"] == "Overdue" for p in data["procurement"]),
				priced=sum(p["estimated_cost"] is not None for p in data["procurement"]),
				price_evidence=dict(evidence))
