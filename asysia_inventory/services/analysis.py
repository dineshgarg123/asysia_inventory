"""Trusted server-side entry points. No permission checks or public endpoints."""

from asysia_inventory.analytics.engine import Policy, analyze, histories
from asysia_inventory.analytics.history import day


def historical(company, start, end, warehouse=None, item_code=None):
	from .inventory_data import get_stock_movements
	from .openings import openings

	start, end = day(start), day(end)
	rows = get_stock_movements(company, start, end, warehouse, item_code)
	return histories(start, end, openings(company, start, warehouse, item_code), rows)


def current(company, start, warehouse=None, item_code=None, policy=None):
	from frappe.utils import today

	policy = policy or Policy()

	from .inventory_data import get_current_inventory, get_stock_movements
	from .openings import openings
	from .planning import reservations
	from .supply import incoming_orders

	start, end = day(start), day(today())
	bins = get_current_inventory(company, warehouse, item_code)
	hard = reservations(company, warehouse, item_code)
	for row in bins:
		row["reservations_by_type"] = hard.get((row["item_code"], row["warehouse"]), {})
	return analyze(
		start, end, bins,
		openings(company, start, warehouse, item_code),
		get_stock_movements(company, start, end, warehouse, item_code),
		incoming_orders(company, warehouse, item_code), policy,
	)
