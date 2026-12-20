def turnover(h, on_hand, year_days=365):
	days = len(h["daily"])
	if not days or year_days <= 0:
		raise ValueError("Positive periods required")
	average, cost = h["average_value"], h["net_value"]
	ratio = None
	if average is not None and average > 0 and cost is not None and cost >= 0:
		ratio = cost / average
	rate = h["daily_demand"]
	return dict(
		turnover=ratio,
		annual_turnover=None if ratio is None else ratio * year_days / days,
		days_inventory=days / ratio if ratio else None,
		coverage_days=max(0, on_hand) / rate if rate and on_hand is not None else None,
		annual_demand=rate * year_days,
	)
