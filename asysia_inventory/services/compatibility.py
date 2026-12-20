"""ERPNext-specific schema contracts. No cross-site metadata or permission caches."""


class UnsupportedSchema(RuntimeError):
	"""Stop analysis when a required source cannot be interpreted safely."""


def major_version():
	import erpnext
	import frappe

	major = erpnext.__version__.partition(".")[0]
	if major not in {"15", "16", "17"} or frappe.__version__.partition(".")[0] != major:
		raise UnsupportedSchema("ASYSIA requires matching Frappe and ERPNext majors 15, 16 or 17.")
	return int(major)


def require_fields(frappe, doctype, fields):
	meta = frappe.get_meta(doctype)
	missing = [field for field in fields if not meta.has_field(field)]
	if missing:
		raise UnsupportedSchema(f"Unsupported {doctype} schema. Missing {', '.join(missing)}. Check site migrations.")


def wip_condition(frappe, params):
	"""Return the configured legacy default, or None when WIP is company-specific."""
	require_fields(frappe, "Work Order", ("company", "status", "wip_warehouse"))
	if major_version() == 15:
		require_fields(frappe, "Manufacturing Settings", ("default_wip_warehouse",))
		return frappe.db.get_single_value("Manufacturing Settings", "default_wip_warehouse")
	require_fields(frappe, "Company", ("default_wip_warehouse",))
	return None


def reservation_fields(frappe):
	"""Only v15 uses the delivered-only model. Never infer v15 from missing fields."""
	fields = ("item_code", "warehouse", "voucher_type", "reserved_qty", "delivered_qty")
	extra = ("transferred_qty", "consumed_qty")
	if major_version() >= 16:
		fields += extra
	elif any(frappe.get_meta("Stock Reservation Entry").has_field(field) for field in extra):
		raise UnsupportedSchema("Unexpected v15 reservation fields. Verify the reservation model before planning.")
	require_fields(frappe, "Stock Reservation Entry", ("company", *fields))
	return fields


def item_filters(frappe, filters, company):
	"""Apply company-specific item rules in addition to the user's normal visibility."""
	if major_version() == 15 and not frappe.get_meta("Item").has_field("restrict_to_companies"):
		return filters
	require_fields(frappe, "Item", ("restrict_to_companies",))
	try:
		from erpnext.stock.doctype.company_restriction.company_restriction import get_restriction_criterion
	except ImportError as exc:
		raise UnsupportedSchema("Cannot enforce ERPNext Item company restrictions.") from exc
	return [filters, get_restriction_criterion("Item", [company])]


# Also used by the read-only installation check. Standard fields like name and
# docstatus are managed by Frappe and aren't listed in DocType field metadata.
REQUIRED_SCHEMA = {
	"Company": "default_currency",
	"Warehouse": "company warehouse_name warehouse_type is_group disabled is_rejected_warehouse",
	"UOM": "must_be_whole_number",
	"Item": "item_name item_group stock_uom disabled is_stock_item safety_stock lead_time_days min_order_qty",
	"Bin": "item_code warehouse actual_qty projected_qty ordered_qty planned_qty indented_qty reserved_qty "
		   "reserved_stock reserved_qty_for_production reserved_qty_for_production_plan "
		   "reserved_qty_for_sub_contract valuation_rate stock_value",
	"Stock Ledger Entry": "company item_code warehouse posting_date posting_time posting_datetime voucher_type "
						  "voucher_no voucher_detail_no actual_qty qty_after_transaction stock_value valuation_rate "
						  "stock_value_difference is_adjustment_entry is_cancelled stock_uom",
	"Stock Entry": "purpose is_opening is_return",
	"Stock Entry Detail": "s_warehouse t_warehouse",
	"Purchase Order": "company status",
	"Purchase Order Item": "item_code warehouse schedule_date qty received_qty conversion_factor delivered_by_supplier",
	"Purchase Receipt": "company is_return",
	"Purchase Invoice": "company is_return update_stock",
	"Purchase Receipt Item": "item_code warehouse stock_uom base_net_rate conversion_factor",
	"Purchase Invoice Item": "item_code warehouse stock_uom base_net_rate conversion_factor",
}


def check_site():
	"""Read-only Bench diagnostic for an installed, migrated site. Never whitelist."""
	import erpnext
	import frappe

	from asysia_inventory.analytics.configuration import settings_policy

	major = major_version()
	wip_condition(frappe, {})
	reserved = reservation_fields(frappe)
	schema = dict(REQUIRED_SCHEMA)
	schema["Stock Reservation Entry"] = "company " + " ".join(reserved)
	schema["Work Order"] = "company status wip_warehouse"
	if major >= 16:
		schema["Company"] += " default_wip_warehouse"
		schema["Item"] += " restrict_to_companies"
	for doctype, names in schema.items():
		fields = names.split()
		require_fields(frappe, doctype, fields)
		missing = sorted(set(fields) - set(frappe.db.get_table_columns(doctype)))
		if missing:
			raise UnsupportedSchema(f"Missing database columns on {doctype}: {', '.join(missing)}. Check migrations.")
	if not frappe.db.exists("Page", "asysia-inventory"):
		raise UnsupportedSchema("ASYSIA Desk Page missing. Check site migrations.")
	settings_policy(frappe.get_single("ASYSIA Inventory Settings"))
	return dict(frappe=frappe.__version__, erpnext=erpnext.__version__,
				wip_source="Manufacturing Settings" if major == 15 else "Company",
				usage_fields=reserved[4:], metadata="OK")
