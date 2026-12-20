"""Common inventory data access services for ASYSIA."""

from datetime import date

import frappe
from frappe.utils import getdate

from .compatibility import major_version, wip_condition
from .scope import position_criterion


def validate_company(company: str) -> None:
	"""Validate that the requested company exists."""

	if not company or not frappe.db.exists("Company", company):
		frappe.throw(frappe._("A valid company is required."))


def get_current_inventory(
	company: str,
	warehouse: str | None = None,
	item_code: str | None = None,
	*, positions=None,
) -> list[dict]:
	"""Return current inventory positions in stock UOM."""

	validate_company(company)
	if positions is not None and not positions:
		return []
	from frappe.query_builder.functions import Coalesce
	from pypika import Case

	bin_row = frappe.qb.DocType("Bin")
	item = frappe.qb.DocType("Item")
	uom = frappe.qb.DocType("UOM")
	company_row = frappe.qb.DocType("Company")
	location = frappe.qb.DocType("Warehouse")
	work_order = frappe.qb.DocType("Work Order")
	active_work_orders = (
		frappe.qb.from_(work_order)
		.select(work_order.wip_warehouse)
	.where(work_order.company == location.company)
	.where(work_order.docstatus == 1)
	.where(work_order.status.notin(("Completed", "Closed", "Stopped")))
	)
	legacy_default = wip_condition(frappe, {})
	default_wip = (
		location.name == legacy_default
		if major_version() == 15
		else location.name == company_row.default_wip_warehouse
	)
	is_wip = Case().when(default_wip | location.name.isin(active_work_orders), 1).else_(0).as_("is_wip")

	query = (
		frappe.qb.from_(bin_row)
		.inner_join(item).on(item.name == bin_row.item_code)
		.left_join(uom).on(uom.name == item.stock_uom)
		.left_join(company_row).on(company_row.name == company)
		.inner_join(location).on(location.name == bin_row.warehouse)
		.select(
			bin_row.item_code,
			item.item_name,
			item.item_group,
			item.stock_uom,
			item.disabled.as_("item_disabled"),
			bin_row.warehouse,
			location.warehouse_name,
			location.company,
			location.disabled.as_("warehouse_disabled"),
			location.is_rejected_warehouse,
			location.warehouse_type,
			uom.must_be_whole_number,
			is_wip,
			bin_row.reserved_qty_for_production_plan,
			bin_row.reserved_qty_for_sub_contract,
			Coalesce(bin_row.actual_qty, 0).as_("actual_qty"),
			Coalesce(bin_row.projected_qty, 0).as_("projected_qty"),
			Coalesce(bin_row.ordered_qty, 0).as_("ordered_qty"),
			Coalesce(bin_row.planned_qty, 0).as_("planned_qty"),
			Coalesce(bin_row.indented_qty, 0).as_("indented_qty"),
			Coalesce(bin_row.reserved_qty, 0).as_("reserved_qty"),
			Coalesce(bin_row.reserved_stock, 0).as_("reserved_stock"),
			Coalesce(bin_row.reserved_qty_for_production, 0).as_("reserved_qty_for_production"),
			Coalesce(bin_row.valuation_rate, 0).as_("valuation_rate"),
			Coalesce(bin_row.stock_value, 0).as_("stock_value"),
			Coalesce(item.safety_stock, 0).as_("safety_stock"),
			Coalesce(item.lead_time_days, 0).as_("lead_time_days"),
			Coalesce(item.min_order_qty, 0).as_("min_order_qty"),
		)
		.where(location.company == company)
		.where(location.is_group == 0)
		.where(item.is_stock_item == 1)
		.orderby(bin_row.item_code, bin_row.warehouse)
	)
	if warehouse:
		query = query.where(bin_row.warehouse == warehouse)
	if item_code:
		query = query.where(bin_row.item_code == item_code)
	position_scope = position_criterion(bin_row.item_code, bin_row.warehouse, positions)
	if position_scope is not None:
		query = query.where(position_scope)
	return query.run(as_dict=True)


def get_stock_movements(
	company: str,
	from_date: str | date,
	to_date: str | date,
	warehouse: str | None = None,
	item_code: str | None = None,
	*, positions=None, limit: int | None = None,
) -> list[dict]:
	"""Return valid historical stock ledger movements."""

	validate_company(company)
	from frappe.query_builder.functions import Coalesce

	start_date = getdate(from_date)
	end_date = getdate(to_date)
	if start_date > end_date:
		frappe.throw(frappe._("From date cannot exceed to date."))
	if limit is not None and (type(limit) is not int or limit < 1):
		raise ValueError("Invalid movement limit")
	if positions is not None and not positions:
		return []

	ledger = frappe.qb.DocType("Stock Ledger Entry")
	stock_entry = frappe.qb.DocType("Stock Entry")
	stock_detail = frappe.qb.DocType("Stock Entry Detail")
	query = (
		frappe.qb.from_(ledger)
		.left_join(stock_entry)
		.on((ledger.voucher_type == "Stock Entry") & (stock_entry.name == ledger.voucher_no))
		.left_join(stock_detail)
		.on((ledger.voucher_type == "Stock Entry") & (stock_detail.name == ledger.voucher_detail_no)
			& (stock_detail.parent == stock_entry.name))
		.select(
			ledger.name,
			ledger.item_code,
			ledger.warehouse,
			ledger.company,
			ledger.posting_date,
			ledger.posting_time,
			ledger.posting_datetime,
			ledger.creation,
			ledger.voucher_type,
			ledger.voucher_no,
			ledger.voucher_detail_no,
			ledger.actual_qty,
			ledger.qty_after_transaction,
			ledger.valuation_rate,
			ledger.stock_value,
			ledger.stock_value_difference,
			ledger.is_adjustment_entry,
			ledger.stock_uom,
			stock_entry.purpose.as_("stock_entry_purpose"),
			stock_entry.is_opening,
			stock_entry.is_return,
			stock_detail.s_warehouse.as_("source_warehouse"),
			stock_detail.t_warehouse.as_("target_warehouse"),
		)
		.where(ledger.company == company)
		.where(ledger.posting_date >= start_date)
		.where(ledger.posting_date <= end_date)
		.where(Coalesce(ledger.is_cancelled, 0) == 0)
		.orderby(ledger.posting_datetime, ledger.creation, ledger.name)
	)
	if warehouse:
		query = query.where(ledger.warehouse == warehouse)
	if item_code:
		query = query.where(ledger.item_code == item_code)
	position_scope = position_criterion(ledger.item_code, ledger.warehouse, positions)
	if position_scope is not None:
		query = query.where(position_scope)
	if limit is not None:
		query = query.limit(limit)
	return query.run(as_dict=True)
