"""Read-only Bench checks. Never expose these user-switching helpers as RPCs."""

from contextlib import contextmanager
from math import isclose

from asysia_inventory.services.dashboard import SETTINGS


def _check(condition, label):
	if not condition:
		raise AssertionError(label)


@contextmanager
def _as_user(frappe, user):
	original = frappe.session.user
	_check(original == "Administrator", "Run from an Administrator bench console")
	if user != "Guest":
		_check(user and user != original and frappe.db.get_value("User", user, "enabled"), "Missing test user")
	try:
		frappe.set_user(user)
		_check(frappe.session.user == user, "Test user mismatch")
		yield
	finally:
		frappe.set_user(original)


def _denied(frappe, operation, **filters):
	try:
		operation(**filters)
	except frappe.PermissionError:
		return
	raise AssertionError("Expected inventory permission denial")


def guest(company="ASYSIA permission check"):
	"""Safe negative smoke test even without any test data."""
	import frappe

	from asysia_inventory.api import dashboard

	today = frappe.utils.today()
	with _as_user(frappe, "Guest"):
		_denied(frappe, frappe.is_whitelisted, method=dashboard)
		for export in (0, 1):
			_denied(frappe, dashboard, company=company, start=today, end=today, exporting=export)
	return {"guest_dashboard": "denied", "guest_export": "denied"}


def _scope(result, company, item, warehouse):
	_check(result["company"] == company, "Company mismatch")
	_check(len(result["positions"]) == 1, "Expected exactly one authorized position")
	_check(not result["transfers"], "Unexpected transfer outside a single warehouse")
	for table in ("positions", "procurement", "consolidated"):
		for row in result[table]:
			_check(row["company"] == company and row["item_code"] == item, "Unauthorized company or item")
			if table == "consolidated":
				line, = result["procurement"]
				_check(row["warehouses"] == 1 and row["breakdown"] == f'{warehouse} ({line["qty"]})',
					   "Unexpected consolidation")
			else:
				_check(row["warehouse"] == warehouse, "Unauthorized warehouse")


def isolated(company, warehouse, item, other_company, hidden_warehouse, hidden_item, outsider,
			 reader, buyer, start):
	"""Use the documented isolated fixture. No inserts, transaction submissions or permission changes."""
	import frappe

	from asysia_inventory.api import dashboard

	_check(len({reader, buyer, outsider, "Guest", "Administrator"}) == 5, "Use three separate test accounts")
	_check(company != other_company and warehouse != hidden_warehouse and item != hidden_item, "Invalid scope")
	args = dict(company=company, start=start, end=frappe.utils.today())
	report = guest(company)
	# Denials must be tested against real documents and a populated control scope.
	_check(frappe.db.exists("Company", other_company), "Missing second company")
	_check(frappe.db.get_value("Warehouse", hidden_warehouse, "company") == company, "Missing hidden warehouse")
	for code, location in ((item, hidden_warehouse), (hidden_item, warehouse)):
		_check(frappe.db.exists("Bin", {"item_code": code, "warehouse": location}), "Missing hidden Bin")
	for user in ("Guest", outsider):
		with _as_user(frappe, user):
			for export in (0, 1):
				_denied(frappe, dashboard, **args, exporting=export)
	for user in (buyer, reader):
		with _as_user(frappe, user):
			_check(not frappe.has_permission(SETTINGS, "write"), "Unexpected settings write access")
			for change in (dict(company=other_company), dict(warehouse=hidden_warehouse), dict(item_code=hidden_item)):
				for export in (0, 1):
					_denied(frappe, dashboard, **{**args, **change}, exporting=export)
			result = dashboard(**args)
			_scope(result, company, item, warehouse)
			_check(len(result["procurement"]) == 1, "Expected one shortage")
			order = result["procurement"][0]
			if user == buyer:
				_scope(dashboard(**args, exporting=1), company, item, warehouse)
				_check((order["price_source"] or "").startswith("Purchase Receipt · "), "Missing receipt evidence")
				_check(isclose(order["net_unit_price"], 10) and isclose(order["estimated_cost"], 60),
					   "Unexpected receipt price or extended cost")
				_verify_reservation(frappe, company, warehouse, item)
			else:
				_denied(frappe, dashboard, **args, exporting=1)
				_check(not result["can_export"] and order["net_unit_price"] is None
					   and order["estimated_cost"] is None and result["consolidated"][0]["estimated_cost"] is None,
					   "Unexpected export or pricing access")
			p = result["positions"][0]
			_check(not p["reservation_conflict"] and p["actual_qty"] == 6 and p["protected_reservations"] == 2
				   and p["available_qty"] == 4 and order["qty"] == 6, "Unexpected reservation or shortage")
	return dict(report, isolation="PASS", pricing="PASS", reservations="PASS", settings="PASS")


def _verify_reservation(frappe, company, warehouse, item):
	from asysia_inventory.services.compatibility import reservation_fields

	fields = reservation_fields(frappe)
	rows = frappe.get_list("Stock Reservation Entry", fields=list(fields), limit_page_length=0,
						   filters=dict(docstatus=1, company=company, warehouse=warehouse, item_code=item))
	outstanding = sum(max(0, row["reserved_qty"] - sum(row[k] or 0 for k in fields[4:])) for row in rows)
	_check(isclose(outstanding, 2), "Expected two outstanding units in readable submitted reservations")
