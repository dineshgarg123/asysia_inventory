"""One-shot synthetic ERPNext fixture, outside the installed application package."""

import os
import sys
from pathlib import Path

SITE = "asysia-qa.localhost"
COMPANY = "ASYSIA QA"
OTHER = "ASYSIA Other"
BUYER_ROLE = "ASYSIA QA Buyer"


def require(condition, message):
	if not condition:
		raise RuntimeError(message)


def guard(fw, verify):
	require(os.getenv("ASYSIA_ISOLATED") == "fresh-install", "Missing isolation flag")
	require(fw.local.site == SITE and fw.conf.db_name == "asysia_ci" and fw.conf.db_host == "db",
			"Refusing unexpected site or database")
	require(fw.session.user == "Administrator", "Expected isolated Administrator")
	require(fw.__version__.partition(".")[0] in ("15", "16"), "Only stable acceptance images are permitted")
	if not verify:
		for dt in ("Company", "Stock Ledger Entry", "Purchase Receipt", "Sales Order", "Stock Reservation Entry"):
			require(not fw.db.count(dt), "Refusing populated site")


def insert(dt, **values):
	return frappe.get_doc({"doctype": dt, **values}).insert()


def setup_masters():
	from erpnext.setup.setup_wizard import setup_wizard

	year = frappe.utils.today()[:4]
	args = frappe._dict(company_name=COMPANY, company_abbr="AQ", country="United States", currency="USD",
						fy_start_date=f"{year}-01-01", fy_end_date=f"{year}-12-31", domain="Manufacturing",
						chart_of_accounts="Standard", language="English", timezone="UTC")
	setup_wizard.stage_fixtures(args)
	setup_wizard.setup_company(args)
	setup_wizard.setup_defaults(args)
	insert("Company", company_name=OTHER, abbr="AO", country=args.country, default_currency="USD",
		   create_chart_of_accounts_based_on="Standard Template", chart_of_accounts="Standard")
	settings = frappe.get_single("Stock Settings")
	settings.enable_stock_reservation = 1
	settings.allow_negative_stock = 0
	settings.save()
	insert("UOM", uom_name="QA Pack", must_be_whole_number=1)
	for code in ("QA-ITEM", "QA-PRIVATE"):
		insert("Item", item_code=code, item_name=code, item_group="Products", stock_uom="Nos",
			   is_stock_item=1, safety_stock=10, is_purchase_item=1, is_sales_item=1,
			   uoms=[dict(uom="Nos", conversion_factor=1), dict(uom="QA Pack", conversion_factor=2)])
	supplier = insert("Supplier", supplier_name="QA Supplier", supplier_type="Company", supplier_group="Services")
	customer = insert("Customer", customer_name="QA Customer", customer_type="Individual",
					  customer_group="Individual", territory=args.country)
	return supplier.name, customer.name


def warehouse(company, name):
	parent = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name")
	require(parent, "Missing ERPNext warehouse root")
	return insert("Warehouse", company=company, warehouse_name=name, parent_warehouse=parent).name


def visible_warehouse(fw, *, create=False):
	"""Use the v16 Company default as the single visible fixture warehouse."""
	if fw.__version__.partition(".")[0] == "16":
		# All-DocType Warehouse User Permissions also filter Company.default_warehouse.
		# Resolve the generated name before switching users. Never widen the grant.
		rows = fw.get_list("Company", filters={"name": COMPANY}, fields=["name", "default_warehouse"])
		require(len(rows) == 1 and rows[0]["name"] == COMPANY, "Missing QA Company")
		name = rows[0].get("default_warehouse")
		require(name, "Missing v16 default warehouse")
		filters = dict(name=name, company=COMPANY, is_group=0, disabled=0, is_rejected_warehouse=0)
	else:
		if create:
			return warehouse(COMPANY, "QA Visible")
		filters = dict(company=COMPANY, warehouse_name="QA Visible")
	rows = fw.get_list("Warehouse", filters=filters, fields=["name", "company"])
	require(len(rows) == 1 and rows[0]["company"] == COMPANY, "Invalid QA warehouse or company")
	return rows[0]["name"]


def check_company_access(fw, role):
	"""Check the real restricted session before testing filters that should be denied."""
	rows = fw.get_list("Company", filters={"name": COMPANY}, fields=["name", "default_currency"])
	require(len(rows) == 1, f"{role}: expected one visible QA Company, got {len(rows)}")
	require(rows[0].get("name") == COMPANY, f"{role}: unexpected Company name")
	require(rows[0].get("default_currency") == "USD", f"{role}: missing or unexpected Company currency")
	require(fw.has_permission("Company", "read", doc=COMPANY), f"{role}: Company document denied")
	require(not fw.get_list("Company", filters={"name": OTHER}, fields=["name"]),
			f"{role}: other Company visible")
	require(not fw.has_permission("Company", "read", doc=OTHER), f"{role}: other Company document accessible")


def transactions():
	supplier, customer = setup_masters()
	visible = visible_warehouse(frappe, create=True)
	hidden = warehouse(COMPANY, "QA Hidden")
	other = warehouse(OTHER, "QA Other")
	# Separate receipts keep the visible parent free of inaccessible sibling lines.
	for company, location, code, packs in (
		(COMPANY, visible, "QA-ITEM", 3), (COMPANY, hidden, "QA-ITEM", 50),
		(COMPANY, visible, "QA-PRIVATE", 40), (OTHER, other, "QA-ITEM", 60),
	):
		line = dict(item_code=code, warehouse=location, qty=packs, received_qty=packs,
					uom="QA Pack", stock_uom="Nos", conversion_factor=2, rate=20)
		receipt = insert("Purchase Receipt", company=company, supplier=supplier,
						 currency="USD", conversion_rate=1, items=[line])
		receipt.submit()
		row = receipt.items[0]
		require(row.base_net_rate == 20 and row.stock_qty == 2 * packs, "Unexpected receipt UOM or net rate")
	due = frappe.utils.add_days(frappe.utils.today(), 1)
	order = insert("Sales Order", company=COMPANY, customer=customer, delivery_date=due,
				   currency="USD", conversion_rate=1, reserve_stock=1, order_type="Sales",
				   items=[dict(item_code="QA-ITEM", qty=2, rate=15, warehouse=visible,
							   uom="Nos", conversion_factor=1, delivery_date=due, reserve_stock=1)])
	order.submit()
	criteria = dict(voucher_type="Sales Order", voucher_no=order.name, docstatus=1)
	if not frappe.db.exists("Stock Reservation Entry", criteria):
		order.reload()
		order.create_stock_reservation_entries(notify=False)
	require(frappe.db.count("Stock Reservation Entry", criteria) == 1, "Expected a submitted reservation")
	return visible


def provision_users(visible):
	from frappe.permissions import add_permission, setup_custom_perms, update_permission_property

	insert("Role", role_name=BUYER_ROLE, desk_access=1)
	insert("Role", role_name="ASYSIA QA Outsider", desk_access=1)
	# Customize permissions only in the disposable site. Keep standard DocPerm rows intact.
	for dt in ("Company", "Item", "Warehouse", "Item Group", "Bin", "Stock Ledger Entry",
			   "Stock Reservation Entry", "UOM"):
		setup_custom_perms(dt)
		filters = dict(parent=dt, role="Stock User", permlevel=0, if_owner=0)
		if not frappe.db.exists("Custom DocPerm", filters):
			add_permission(dt, "Stock User")
		update_permission_property(dt, "Stock User", 0, "read", 1)
		if dt == "Stock Ledger Entry":
			update_permission_property(dt, "Stock User", 0, "export", 0)
			add_permission(dt, BUYER_ROLE)
			update_permission_property(dt, BUYER_ROLE, 0, "export", 1)
	setup_custom_perms("Purchase Receipt")
	for name in frappe.get_all("Custom DocPerm", filters=dict(parent="Purchase Receipt", role="Stock User"),
							   pluck="name"):
		perm = frappe.get_doc("Custom DocPerm", name)
		perm.role = BUYER_ROLE
		perm.save()
	if not frappe.db.exists("Custom DocPerm", dict(parent="Purchase Receipt", role=BUYER_ROLE, permlevel=0)):
		add_permission("Purchase Receipt", BUYER_ROLE)
	for key, roles in (("reader", ["Stock User"]), ("buyer", ["Stock User", BUYER_ROLE]),
					   ("outsider", ["ASYSIA QA Outsider"])):
		user = insert("User", email=f"{key}@example.test", first_name=key.title(), enabled=1,
					  send_welcome_email=0, roles=[dict(role=role) for role in roles])
		if key != "outsider":
			for dt, value in (("Company", COMPANY), ("Warehouse", visible), ("Item", "QA-ITEM")):
				insert("User Permission", user=user.name, allow=dt, for_value=value, apply_to_all_doctypes=1)
	frappe.clear_cache()


def verify_fixture():
	from asysia_inventory.tests.security_check import _as_user, isolated

	def location(name):
		return frappe.db.get_value("Warehouse", dict(warehouse_name=name, company=COMPANY), "name")

	users = {key: frappe.db.get_value("User", {"email": f"{key}@example.test"}, "name")
			 for key in ("reader", "buyer", "outsider")}
	counts = {"Purchase Receipt": 4, "Sales Order": 1, "Stock Reservation Entry": 1}
	for dt, count in counts.items():
		require(frappe.db.count(dt, {"docstatus": 1}) == count, "Unexpected submitted fixture count")
	start = frappe.db.get_value("Purchase Receipt", {"company": COMPANY}, "posting_date")
	visible = visible_warehouse(frappe)
	for role in ("buyer", "reader"):
		with _as_user(frappe, users[role]):
			check_company_access(frappe, role)
	result = isolated(company=COMPANY, warehouse=visible, item="QA-ITEM",
					  other_company=OTHER, hidden_warehouse=location("QA Hidden"), hidden_item="QA-PRIVATE",
					  start=str(start), **users)
	print(result)


if __name__ == "__main__":
	require(Path(__file__).resolve() == Path("/opt/qa/provision.py") and Path("/.dockerenv").exists(),
			"Use the dedicated Docker acceptance runner")
	require(Path.cwd() == Path("/home/frappe/frappe-bench/sites") and sys.argv[1:] in ([], ["--verify"]),
			"Unexpected bench or arguments")
	import frappe

	frappe.init(site=SITE, sites_path=str(Path.cwd()))
	try:
		frappe.connect()
		guard(frappe, bool(sys.argv[1:]))
		if not sys.argv[1:]:
			provision_users(transactions())
			# Fixture records must survive disconnect for the later migration and verify process.
			frappe.db.commit()  # nosemgrep: frappe-manual-commit - guarded fixture needs persistence; see docs/security-scan-dispositions.md.
		verify_fixture()
	finally:
		frappe.destroy()
