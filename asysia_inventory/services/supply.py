"""Read submitted supplier orders with open quantities in stock UOM."""

from .scope import position_criterion


def incoming_orders(company, warehouse=None, item_code=None, *, positions=None):
	"""Outstanding submitted supplier orders, in stock UOM."""
	import frappe
	from frappe.query_builder.functions import Coalesce
	if positions is not None and not positions:
		return []
	line = frappe.qb.DocType("Purchase Order Item")
	order = frappe.qb.DocType("Purchase Order")
	query = (
		frappe.qb.from_(line)
		.join(order)
		.on(order.name == line.parent)
		.select(
			order.name.as_("purchase_order"),
			line.item_code,
			line.warehouse,
			line.schedule_date,
			((line.qty - Coalesce(line.received_qty, 0)) * line.conversion_factor).as_("qty"),
		)
		.where(order.company == company)
		.where(order.docstatus == 1)
		.where(order.status.isin(("To Receive", "To Receive and Bill")))
		.where(Coalesce(line.delivered_by_supplier, 0) == 0)
		.where(line.qty > Coalesce(line.received_qty, 0))
		.where(line.conversion_factor > 0)
		.orderby(line.schedule_date, line.name)
	)
	if warehouse:
		query = query.where(line.warehouse == warehouse)
	if item_code:
		query = query.where(line.item_code == item_code)
	position_scope = position_criterion(line.item_code, line.warehouse, positions)
	if position_scope is not None:
		query = query.where(position_scope)
	return query.run(as_dict=True)
