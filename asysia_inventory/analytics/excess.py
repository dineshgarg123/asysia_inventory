def excess(h, available, rate, safety=0, lead=0, target_days=60, slow_days=30, idle_days=90):
	if not 0 < slow_days < idle_days or min(target_days, safety, lead) < 0:
		raise ValueError("Invalid stock policy")
	last = h["last_demand"]
	age = (h["daily"][-1]["date"] - last).days if last else len(h["daily"])
	if age >= idle_days:
		status = "nonmoving"
	elif age >= slow_days:
		status = "slow"
	else:
		status = "active" if last else "insufficient history"
	target = safety + h["daily_demand"] * max(target_days, lead)
	qty = max(0, available - target) if available is not None else None
	value = None if qty is None or rate is None or rate < 0 else qty * rate
	return dict(activity=status, inactive_days_observed=age, target_qty=target,
				excess_qty=qty, excess_value=value)
