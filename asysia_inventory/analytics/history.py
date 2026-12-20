"""Calendar-day histories for one item at one warehouse."""

from collections import defaultdict
from datetime import date, timedelta
from math import isfinite
from statistics import mean


def day(value):
	return date.fromisoformat(str(value)[:10])


def movement(row):
	q = row["actual_qty"]
	if q is None:
		raise ValueError("Missing ledger quantity")
	purpose = row.get("stock_entry_purpose")
	voucher = row["voucher_type"]
	if not q or row.get("is_adjustment_entry") or row.get("is_opening") in ("Yes", 1):
		return "adjustment"
	if voucher in ("Delivery Note", "Sales Invoice", "POS Invoice"):
		return "consumption" if q < 0 else "return_in"
	if voucher in ("Purchase Receipt", "Purchase Invoice", "Subcontracting Receipt"):
		return "receipt" if q > 0 else "return_out"
	if voucher == "Stock Entry":
		if (row.get("source_warehouse") and row.get("target_warehouse")) or purpose in (
			"Material Transfer", "Material Transfer for Manufacture", "Send to Subcontractor"
		):
			return "transfer"
		if row.get("is_return") or purpose == "Subcontracting Return":
			return "return_in" if q > 0 else "return_out"
		if purpose in ("Material Issue", "Material Receipt", "Manufacture", "Repack",
					   "Material Consumption for Manufacture", "Disassemble"):
			return "consumption" if q < 0 else "receipt"
	return "adjustment"


def _opening(opening, events):
	"""Use only the first event of a complete ledger window. Never skip a reset."""
	if opening:
		qty, value = opening.get("qty_after_transaction"), opening.get("stock_value")
		return qty, value, "ledger" if None not in (qty, value) else "partial ledger"
	if not events:
		return None, None, "no evidence"
	first = min(events[min(events)], key=_order)
	if first.get("voucher_type") == "Stock Reconciliation":
		return None, None, "reconciliation"
	if first.get("is_adjustment_entry") or not first.get("actual_qty"):
		return None, None, "adjustment"
	fields = ("qty_after_transaction", "actual_qty", "stock_value", "stock_value_difference")
	if any(first.get(k) is None or not isfinite(first[k]) for k in fields):
		return None, None, "incomplete entry"
	qty = first["qty_after_transaction"] - first["actual_qty"]
	value = first["stock_value"] - first["stock_value_difference"]
	if abs(qty) < 1e-9 and abs(value) > 0.01:
		return None, None, "inconsistent residual"
	return qty, value, "reconstructed"


def history(start, end, rows, opening=None):
	start, end = day(start), day(end)
	if end < start:
		raise ValueError("Invalid history range")
	events = defaultdict(list)
	for row in rows:
		when = day(row["posting_date"])
		if start <= when <= end:
			events[when].append(row)

	qty, value, source = _opening(opening, events)
	result = dict(opening_qty=qty, opening_value=value, opening_source=source)
	daily = []
	gross_value = returned_value = 0
	last = None
	for offset in range((end - start).days + 1):
		when = start + timedelta(days=offset)
		flows = dict(consumption=0, receipt=0, transfer=0, return_in=0, return_out=0, adjustment=0)
		for row in sorted(events[when], key=_order):
			kind = movement(row)
			change = row["actual_qty"]
			flows[kind] += change if kind in ("adjustment", "transfer") else abs(change)
			delta = row.get("stock_value_difference")
			if kind == "consumption":
				last = when
				gross_value = None if None in (gross_value, delta) else gross_value - delta
			elif kind == "return_in":
				returned_value = None if None in (returned_value, delta) else returned_value + delta
			qty, value = row.get("qty_after_transaction"), row.get("stock_value")
		daily.append(dict(date=when, qty=qty, value=value, **flows))

	demand = [d["consumption"] for d in daily]
	result.update(
		daily=daily, gross_qty=sum(demand), gross_value=gross_value,
		net_qty=sum(demand) - sum(d["return_in"] for d in daily),
		net_value=None if None in (gross_value, returned_value) else gross_value - returned_value,
		last_demand=last, demand_days=sum(q > 0 for q in demand), daily_demand=mean(demand),
		average_qty=_average(daily, "qty"), average_value=_average(daily, "value"),
	)
	return result


def _order(row):
	# MariaDB TIME may arrive as a timedelta with an unpadded hour.
	stamp = row.get("posting_time") or row.get("posting_datetime") or "00:00:00"
	clock = str(stamp).split()[-1]
	hour, _, rest = clock.partition(":")
	return (hour.zfill(2), rest, str(row.get("creation") or ""), row.get("name") or "")


def _average(daily, field):
	values = [d[field] for d in daily]
	return None if None in values else mean(values)
