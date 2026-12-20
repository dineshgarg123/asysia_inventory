from calendar import monthrange
from collections import defaultdict
from math import isfinite
from statistics import mean, pstdev, pvariance


def variability(demand, x=0.5, y=1.0, intermittent_below=0.5, adi_limit=1.32, cv2_limit=0.49):
	values = list(demand)
	if not (1 <= adi_limit < float("inf") and 0 <= cv2_limit < float("inf")):
		raise ValueError("Invalid demand pattern limits")
	if not 0 <= x < y or not 0 <= intermittent_below <= 1:
		raise ValueError("Invalid variability limits")
	if not values or any(v is None or v < 0 or not isfinite(v) for v in values):
		raise ValueError("Expected complete nonnegative daily demand")
	positive = [v for v in values if v > 0]
	frequency = len(positive) / len(values)
	adi = len(values) / len(positive) if positive else None
	cv2 = pvariance(positive) / mean(positive) ** 2 if len(positive) >= 2 else None
	pattern = "no demand" if not positive else "insufficient history"
	if cv2 is not None:
		if adi >= adi_limit:
			pattern = "lumpy" if cv2 >= cv2_limit else "intermittent"
		else:
			pattern = "erratic" if cv2 >= cv2_limit else "smooth"
	sigma = pstdev(values)
	cv = sigma / mean(values) if frequency else None
	label = "N" if cv is None else "X" if cv <= x else "Y" if cv <= y else "Z"
	return dict(adi=adi, positive_cv_squared=cv2, demand_pattern=pattern,
				xyz=label, frequency=frequency, stddev=sigma, cv=cv,
				intermittent=0 < frequency < intermittent_below)


def period_variability(daily, period, policy):
	"""Use calendar sums, including the observed portion of boundary periods."""
	if period not in ("daily", "weekly", "monthly"):
		raise ValueError("Invalid demand period")
	partial = 0
	if period == "daily":
		values = [row["consumption"] for row in daily]
	else:
		buckets = defaultdict(list)
		for row in daily:
			when = row["date"]
			key = when.isocalendar()[:2] if period == "weekly" else (when.year, when.month)
			buckets[key].append(row["consumption"])
		values = [sum(v) for v in buckets.values()]
		partial = sum(
			len(v) < (7 if period == "weekly" else monthrange(*k)[1]) for k, v in buckets.items()
		)
	result = variability(
		values, policy.x, policy.y, policy.intermittent_below, policy.adi_limit, policy.cv2_limit,
	)
	if period != "daily" and len(values) < 2 and result["frequency"]:
		result.update(xyz=None, cv=None, stddev=None)
	return dict(result, period_count=len(values), partial_periods=partial)


STRATEGIES = {
	"AX": "Review frequently and replenish against steady demand.",
	"AY": "Review high-value demand swings and supplier lead time.",
	"AZ": "Check open requirements before committing high-value stock.",
	"BX": "Review fixed reorder points periodically.",
	"BY": "Adjust buffers as demand changes.",
	"BZ": "Review intermittent orders and internal surplus first.",
	"CX": "Consider simple periodic replenishment.",
	"CY": "Review low-value buffers and order frequency.",
	"CZ": "Consider demand-triggered purchasing and transfers.",
}


def strategy(abc, xyz):
	if xyz == "N":
		return "Check for dormant stock before buying."
	return STRATEGIES.get(f"{abc}{xyz}")
