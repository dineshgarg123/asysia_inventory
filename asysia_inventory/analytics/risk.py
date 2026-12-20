from datetime import date, timedelta
from math import ceil, isfinite


def stockout(as_of, available, demand, lead=0, safety=0, incoming=(), review_days=1,
			 critical_days=0, high_days=0):
	"""Project from close of as_of. Receipts precede demand on their due date."""
	if available is None:
		return dict(risk="unknown", shortage_qty=None, stockout_date=None, action="Verify balance")
	if not all(isfinite(x) for x in (available, demand, lead, safety, review_days)):
		raise ValueError("Non-finite stock policy")
	if min(demand, lead, safety) < 0 or review_days < 1 or not 0 <= critical_days <= high_days:
		raise ValueError("Invalid replenishment policy")
	horizon = ceil(max(lead, review_days))
	total = included = excluded = 0
	low = available
	depletion = 0 if available <= 0 and (demand or available < 0) else None
	for due, qty in sorted(incoming, key=lambda pair: pair[0] or date.min):
		if qty is None or not isfinite(qty) or qty <= 0:
			continue
		if not due or due <= as_of:
			excluded += qty
			continue
		offset = (due - as_of).days
		if offset <= horizon:
			low = min(low, available + total - demand * (offset - 1))
			included += qty
		if demand and depletion is None and available + total <= demand * (offset - 1):
			depletion = ceil((available + total) / demand)
		total += qty
	if demand and depletion is None:
		depletion = ceil((available + total) / demand)
	low = min(low, available + included - demand * horizon)
	shortage = max(0, safety - low)
	if depletion is not None and depletion <= max(horizon, critical_days):
		level, action = "critical", "Check immediate transfer or expedite supply"
	elif depletion is not None and depletion <= high_days:
		level, action = "high", "Review supply before projected depletion"
	elif shortage:
		level, action = "high", "Restore safety stock within lead time"
	elif not demand:
		level, action = "no demand", "Review inactive stock"
	else:
		level, action = "low", "Monitor scheduled receipts"
	projected = None
	if depletion is not None and depletion <= (date.max - as_of).days:
		projected = as_of + timedelta(days=depletion)
	return dict(risk=level, action=action, shortage_qty=shortage, stockout_date=projected,
				incoming_qty=included, excluded_qty=excluded, horizon_days=horizon)
