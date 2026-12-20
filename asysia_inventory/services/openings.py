"""Internal batch lookup of the last valid ledger snapshot before a window."""


def openings(company, start, warehouse=None, item_code=None, *, positions=None):
	import frappe
	from pypika import Order, analytics

	from .inventory_data import validate_company
	from .scope import position_criterion

	validate_company(company)
	if positions is not None and not positions:
		return []
	ledger = frappe.qb.DocType("Stock Ledger Entry")
	sequence = (
		analytics.RowNumber()
		.over(ledger.item_code, ledger.warehouse)
		.orderby(ledger.posting_date, ledger.posting_time, ledger.creation, ledger.name, order=Order.desc)
		.as_("sequence_no")
	)
	query = (
		frappe.qb.from_(ledger)
		.select(
			ledger.name,
			ledger.item_code,
			ledger.warehouse,
			ledger.qty_after_transaction,
			ledger.stock_value,
			ledger.valuation_rate,
			sequence,
		)
		.where(ledger.company == company)
		.where(ledger.posting_date < start)
		.where(ledger.is_cancelled == 0)
	)
	if warehouse:
		query = query.where(ledger.warehouse == warehouse)
	if item_code:
		query = query.where(ledger.item_code == item_code)
	position_scope = position_criterion(ledger.item_code, ledger.warehouse, positions)
	if position_scope is not None:
		query = query.where(position_scope)

	snapshots = query.as_("snapshots")
	return (
		frappe.qb.from_(snapshots)
		.select(snapshots.name, snapshots.item_code, snapshots.warehouse, snapshots.qty_after_transaction,
				snapshots.stock_value, snapshots.valuation_rate)
		.where(snapshots.sequence_no == 1)
		.run(as_dict=True)
	)
