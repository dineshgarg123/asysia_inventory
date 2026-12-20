"""Classify item values within one comparison group."""

from math import fsum, isfinite


def classify(values, a=0.8, b=0.95):
	if not 0 < a < b <= 1:
		raise ValueError("Expected 0 < A < B <= 1")
	valid = {k: v for k, v in values.items() if v is not None and isfinite(v) and v > 0}
	total = fsum(valid.values())
	result = {k: "N" if v == 0 else None for k, v in values.items()}
	running = 0
	for key in sorted(valid, key=lambda k: (-valid[k], k)):
		share = running / total
		result[key] = "A" if share < a else "B" if share < b else "C"
		running += valid[key]
	return result


def rankings(histories, **limits):
	"""Input keys are (item, warehouse) within one company."""
	company = {}
	warehouses = {}
	for (item, warehouse), h in sorted(histories.items()):
		value = h["gross_value"]
		warehouses.setdefault(warehouse, {})[item] = value
		prior = company.get(item, 0)
		company[item] = None if prior is None or value is None or value < 0 else prior + value
	return classify(company, **limits), {w: classify(v, **limits) for w, v in warehouses.items()}
