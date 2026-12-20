"""Batch reservation evidence for live planning only."""

from .compatibility import reservation_fields


def reservations(company, warehouse=None, item_code=None):
	import frappe
	from frappe.query_builder.functions import Coalesce, Sum

	fields = reservation_fields(frappe)
	entry = frappe.qb.DocType("Stock Reservation Entry")
	used = None
	for field in fields[4:]:
		value = Coalesce(getattr(entry, field), 0)
		used = value if used is None else used + value
	query = (
		frappe.qb.from_(entry)
		.select(
			entry.item_code,
			entry.warehouse,
			entry.voucher_type,
			Sum(entry.reserved_qty - used).as_("outstanding"),
		)
		.where(entry.company == company)
		.where(entry.docstatus == 1)
		.where(entry.reserved_qty > used)
		.groupby(entry.item_code, entry.warehouse, entry.voucher_type)
	)
	if warehouse:
		query = query.where(entry.warehouse == warehouse)
	if item_code:
		query = query.where(entry.item_code == item_code)
	rows = query.run(as_dict=True)
	result = {}
	for row in rows:
		result.setdefault((row["item_code"], row["warehouse"]), {})[row["voucher_type"]] = row["outstanding"]
	return result
