"""Explain the existing plan in allocation order. Never change suggested quantities."""

from collections import defaultdict
from datetime import date, timedelta
from math import ceil, floor, fsum, isfinite

from .history import day


def _value(qty, rate):
	return qty * rate if rate is not None and isfinite(rate) and rate > 0 else None


def _due(p, transferred, cutoff, deliveries):
	"""First projected safety shortfall or depletion, before this recommendation."""
	balance = p["available_qty"] + transferred
	safety = p["safety_stock"]
	demand = p.get("history", p)["daily_demand"]
	if balance < safety or (balance <= 0 and demand):
		return cutoff
	# Between dated receipts the forecast is linear. Skip whole intervals.
	for offset in sorted(set(deliveries) | {p["horizon_days"] + 1}):
		if demand:
			breach = min(ceil(balance / demand), floor((balance - safety) / demand) + 1)
			if 0 < breach < offset:
				return cutoff + timedelta(days=breach) if breach <= (date.max - cutoff).days else None
		balance += deliveries.get(offset, 0)
	return None


def order_status(order_by, calculated_on):
	if order_by is None:
		return None
	if order_by < calculated_on:
		return "Overdue"
	return "Due today" if order_by == calculated_on else "Upcoming"


def explain(result, bins, incoming, cutoff, costs, *, calculated_on=None, evidence=None):
	"""Inputs have already been restricted to the same user's company and positions."""
	calculated_on = calculated_on or cutoff
	evidence = evidence or {}
	positions = {(p["item_code"], p["warehouse"]): p for p in result["positions"]}
	deliveries = defaultdict(lambda: defaultdict(float))
	for row in incoming:
		key = row["item_code"], row["warehouse"]
		if key in positions and row.get("schedule_date") and (row.get("qty") or 0) > 0:
			offset = (day(row["schedule_date"]) - cutoff).days
			if 0 < offset <= positions[key].get("horizon_days", 0):
				deliveries[key][offset] += row["qty"]
	sent, received = defaultdict(float), defaultdict(float)
	for sequence, move in enumerate(result["transfers"], start=1):
		src = move["item_code"], move["source"]
		dst = move["item_code"], move["target"]
		donor, target = positions[src], positions[dst]
		qty = move["qty"]
		capacity = donor["excess_qty"]
		if donor["must_be_whole_number"]:
			capacity = floor(capacity)
		due = _due(target, received[dst], cutoff, deliveries[dst])
		sent[src] += qty
		received[dst] += qty
		if sent[src] > capacity + 1e-6:
			raise ValueError("Transfer exceeds protected stock")
		maximum = ceil(target["shortage_qty"]) if target["must_be_whole_number"] else target["shortage_qty"]
		if received[dst] > maximum + 1e-6:
			raise ValueError("Transfer exceeds destination requirement")
		price = costs.get((move["item_code"], move["stock_uom"]))
		move.update(
			sequence=sequence, item_name=donor["item_name"], must_be_whole_number=donor["must_be_whole_number"],
			source_on_hand=donor["actual_qty"], protected_qty=donor["target_qty"] + donor["protected_reservations"],
			transferable=capacity, remaining_surplus=max(0, capacity - sent[src]),
			shortage_qty=target["shortage_qty"], remaining_shortage=max(0, target["shortage_qty"] - received[dst]),
			inventory_value=_value(qty, bins[src].get("valuation_rate")), avoidance_value=_value(qty, price),
			required_by=due, priority=target["risk"],
			explanation="Use uncommitted surplus above the source stock target to cover the destination gap.",
		)
	for order in result["procurement"]:
		dst = order["item_code"], order["warehouse"]
		target = positions[dst]
		lead = target.get("procurement_lead_days")
		due = _due(target, received[dst], cutoff, deliveries[dst])
		order_by = None
		if due and lead and 0 < lead <= (due - date.min).days:
			order_by = due - timedelta(days=ceil(lead))
		price = costs.get((order["item_code"], order["stock_uom"]))
		reason = "Eligible transfers cover only part of the gap." if received[dst] else "No eligible surplus remains."
		moq = target.get("min_order_qty")
		if moq is None or not isfinite(moq) or moq <= 0:
			moq = None
		if moq is not None and order["qty"] < moq:
			reason += " Below minimum order quantity. Review consolidation."
		order.update(
			{k: target.get(k) for k in ("item_name", "actual_qty", "protected_reservations", "incoming_qty",
				"shortage_qty", "procurement_lead_days", "stockout_date", "must_be_whole_number")},
			min_order_qty=moq, calculated_on=calculated_on, order_status=order_status(order_by, calculated_on),
			net_unit_price=_value(1, price),
			price_source=evidence.get((order["item_code"], order["stock_uom"]),
				None if price else "No matching stock purchase in period"),
			internal_qty=received[dst], residual_qty=max(0, target["shortage_qty"] - received[dst]),
			required_by=due, order_by=order_by, priority=target["risk"], estimated_cost=_value(order["qty"], price),
			explanation=reason,
		)
	result["consolidated"] = consolidate(result["procurement"])


def consolidate(orders):
	groups = defaultdict(list)
	for order in orders:
		groups[order["company"], order["item_code"], order["stock_uom"]].append(order)
	rows = []
	for _, lines in sorted(groups.items()):
		first = lines[0]
		values = [line["estimated_cost"] for line in lines]
		dates = [line["order_by"] for line in lines]
		earliest = min((d for d in dates if d is not None), default=None)
		status = order_status(earliest, first["calculated_on"])
		if None in dates and status != "Overdue":
			status = None
		rows.append(dict(
			{k: first[k] for k in ("company", "item_code", "item_name", "stock_uom", "must_be_whole_number")},
			qty=fsum(line["qty"] for line in lines), warehouses=len(lines),
			breakdown=" · ".join(f'{r["warehouse"]} ({r["qty"]})' for r in lines),
			estimated_cost=None if None in values else fsum(values),
			order_by=None if None in dates else min(dates),
			calculated_on=first["calculated_on"], order_status=status,
		))
	return rows
