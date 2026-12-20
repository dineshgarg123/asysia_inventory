"""Desk boundary tests using the real SQL fixture and simulated Frappe permissions."""

import importlib
import json
import sys
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from asysia_inventory.analytics.configuration import settings_policy
from asysia_inventory.analytics.engine import Policy
from asysia_inventory.analytics.risk import stockout
from asysia_inventory.services.dashboard import REQUIRED_FIELDS
from asysia_inventory.tests import test_services

MODULE = Path(__file__).parents[1] / "asysia_advanced_inventory_analysis"
SETTINGS = json.loads((MODULE / "doctype/asysia_inventory_settings/asysia_inventory_settings.json").read_text())
DEFAULTS = {f["fieldname"]: f["default"] for f in SETTINGS["fields"] if "default" in f}


def fail(message, kind=ValueError):
	raise kind(message)


class ConfigurationTests(TestCase):
	def test_native_defaults_and_roles(self):
		self.assertEqual(settings_policy(DEFAULTS), Policy())
		self.assertEqual([p["role"] for p in SETTINGS["permissions"] if p.get("write")], ["System Manager"])
		self.assertTrue(SETTINGS["issingle"])

	def test_invalid_settings(self):
		for change in (dict(abc_a=99), dict(abc_b=101), dict(xyz_y=.1), dict(slow_days=95),
					   dict(review_days=0), dict(critical_days=10, high_days=8),
					   dict(warehouse_rules=[dict(warehouse="A")] * 2)):
			with self.assertRaises(ValueError):
				settings_policy(dict(DEFAULTS, **change))

	def test_directional_exceptions(self):
		rules = settings_policy(dict(DEFAULTS, limit_sources="1", limit_destinations="0", warehouse_rules=[
			dict(warehouse="A", source_allowed=1, destination_allowed=0),
			dict(warehouse="B", source_allowed=1, destination_allowed=1, restricted=1),
		])).warehouses
		self.assertEqual([rules.permissions(dict(warehouse=w, stock_uom="kg")) for w in "ABC"],
						 [(True, False), (False, False), (False, True)])

	def test_risk_windows_do_not_inflate_orders(self):
		for on_hand, risk in [(4, "critical"), (6, "high"), (10, "low")]:
			r = stockout(date.today(), on_hand, 1, critical_days=4, high_days=8)
			self.assertEqual((r["risk"], r["shortage_qty"]), (risk, 0))

	def test_controller_denies_non_admin(self):
		fw = Mock()
		fw.session.user = "buyer"
		fw.get_roles.return_value = ["Stock Manager"]
		fw.throw, fw.PermissionError, fw._ = fail, PermissionError, str
		with patch.dict(sys.modules, {"frappe": fw, "frappe.model": Mock(), "frappe.model.document": Mock(Document=dict)}):
			module = importlib.import_module("asysia_inventory.asysia_advanced_inventory_analysis.doctype."
											 "asysia_inventory_settings.asysia_inventory_settings")
			doc = module.ASYSIAInventorySettings(DEFAULTS)
			with self.assertRaises(PermissionError):
				doc.validate()
			fw.get_roles.return_value = ["System Manager"]
			doc.validate()
			fw.session.user = "Guest"
			with self.assertRaises(PermissionError):
				doc.validate()
			fw.session.user = "Administrator"
			fw.get_roles.return_value = []
			doc.validate()


class DashboardTests(TestCase):
	def setUp(self):
		test_services.ServiceTests.setUp(self)
		fw = self.fw = sys.modules["frappe"]
		fw.session.user = "analyst"
		fw.get_roles.return_value = ["Stock User"]
		fw.get_doc.return_value.is_permitted.return_value = True
		fw.get_single.return_value = DEFAULTS
		fw.utils.now.return_value = "2025-01-03 14:00:00"
		fw.local.response_headers = {}
		fw.throw, fw.PermissionError, fw._ = fail, PermissionError, str
		fw.whitelist.side_effect = lambda **kwargs: lambda f: f
		self.denied = set()
		fw.has_permission.side_effect = lambda dt, action, doc=None: (dt, action) not in self.denied
		self.records = {
			"UOM": [dict(name="kg")],
			"Company": [dict(name="C", default_currency="USD")],
			"Warehouse": [dict(name="W", company="C", is_group=0)],
			"Item Group": [dict(name="G")],
			"Item": [dict(name="I", item_group="G", is_stock_item=1)],
			"Bin": [dict(item_code="I", warehouse="W")],
			"Stock Ledger Entry": [dict(name=k) for k in ("1", "2", "4")],
			"Purchase Order": [dict(name="PO")],
		}
		fw.get_hooks.return_value = {}
		fw.is_whitelisted.side_effect = PermissionError
		self.fields = {**REQUIRED_FIELDS, "Purchase Order": "company status",
			"Purchase Receipt": "company is_return", "Purchase Invoice": "company is_return update_stock",
			"Purchase Order Item": "item_code warehouse schedule_date qty received_qty conversion_factor delivered_by_supplier"}
		self.fields["Stock Reservation Entry"] = " ".join(self.schema["Stock Reservation Entry"])
		module = Mock()
		module.get_restriction_criterion.return_value = "scope"
		self.enterContext(patch.dict(sys.modules, {"erpnext.stock.doctype.company_restriction.company_restriction": module}))
		fw.get_meta.side_effect = lambda dt: Mock(has_field=lambda key: key in self.schema.get(dt, ()), get_permitted_fieldnames=lambda **kw: self.fields[dt].split())
		fw.get_list.side_effect = self.allowed
		self.rpc = importlib.import_module("asysia_inventory.api").dashboard

	def allowed(self, dt, filters, fields, limit_page_length):
		if dt == "Item" and isinstance(filters, list):
			filters = filters[0]
		def matches(row):
			for k, v in filters.items():
				if isinstance(v, list):
					self.assertEqual(v[0], "in")
					if row[k] not in v[1]:
						return False
				elif row[k] != v:
					return False
			return True
		return [{f: row.get(f, "fixture") for f in fields} for row in self.records.get(dt, []) if matches(row)]

	def request(self, **filters):
		args = dict(company="C", start="2025-01-01", end="2025-01-03")
		return self.rpc(**{**args, **filters})

	def test_guest_and_role(self):
		self.fw.whitelist.assert_called_once_with(methods=["POST"])
		self.fw.session.user = "Guest"
		with self.assertRaises(PermissionError):
			self.request()
		self.fw.session.user = "buyer"
		self.fw.get_roles.return_value = ["Employee"]
		with self.assertRaises(PermissionError):
			self.request()
		self.fw.get_roles.return_value = ["Stock User"]
		self.fw.get_doc.return_value.is_permitted.return_value = False
		with self.assertRaises(PermissionError):
			self.request()
		self.fw.get_list.assert_not_called()

	def test_permission_denied(self):
		for name in ("Company", "Warehouse", "Item Group", "Item", "Bin", "Stock Ledger Entry"):
			self.denied = {(name, "read")}
			with self.assertRaises(PermissionError):
				self.request()
		self.denied.clear()
		self.fields["Bin"] = "actual_qty"
		with self.assertRaises(PermissionError):
			self.request()

	def test_bad_inputs(self):
		for values in (dict(company=""), dict(company=["C"]), dict(item_code={"name": "I"}),
					   dict(start="not-a-date"), dict(end="2025-01-04"), dict(start="2023-01-01"),
					   dict(end="2024-12-30"), dict(warehouse="  "), dict(exporting=2)):
			with self.assertRaises(ValueError):
				self.request(**values)
		self.fw.get_list.assert_not_called()

	def test_explicit_selection_denied(self):
		for kwargs in (dict(company="D"), dict(warehouse="Hidden"), dict(item_code="Other"),
					   dict(item_group="Private"), dict(company="C' OR 1=1")):
			with self.assertRaises(PermissionError):
				self.request(**kwargs)

	def test_live_and_historical(self):
		live = self.request(item_code="I", warehouse="W", item_group="G")
		p, = live["positions"]
		self.assertEqual((live["currency"], p["stock_value"], p["incoming_qty"]), ("USD", 6, 4))
		self.assertNotIn("daily", p)
		self.assertNotIn("history", p)
		self.assertEqual(self.fw.local.response_headers["Cache-Control"], "private, no-store")
		history = self.request(start="2024-12-30", end="2024-12-31")
		self.assertFalse(history["current"])
		row, = history["positions"]
		self.assertEqual((row["stock_value"], row["actual_qty"], row["incoming_qty"]), (10, 5, 0))

	def test_partial_ledger_fails_closed(self):
		for denied in ("2", "4"):
			self.records["Stock Ledger Entry"] = [dict(name=k) for k in ("2", "4") if k != denied]
			with self.assertRaises(PermissionError):
				self.request()

	def test_export_rechecks_permissions(self):
		self.assertTrue(self.request()["can_export"])
		self.denied.add(("Stock Ledger Entry", "export"))
		self.assertFalse(self.request()["can_export"])
		with self.assertRaises(PermissionError):
			self.request(exporting=1)
		self.denied.clear()
		self.records["Item"].clear()
		self.assertEqual(self.request(exporting=1)["positions"], [])

	def test_no_hidden_supply(self):
		self.records["Purchase Order"].clear()
		self.assertEqual(self.request()["positions"][0]["incoming_qty"], 0)

	def test_hidden_item_warehouse_and_company(self):
		self.db.executescript("""
			INSERT INTO tabWarehouse VALUES ('Secret','Secret',0,'C',0,0,NULL), ('Elsewhere','Other',0,'D',0,0,NULL);
			INSERT INTO tabItem VALUES ('Private','Private','G','kg',0,1,1,0,1);
			INSERT INTO tabBin (item_code, warehouse, actual_qty, stock_value) VALUES
				('I','Secret',9000,90000), ('Private','W',9000,90000), ('I','Elsewhere',9000,90000);
			INSERT INTO `tabStock Ledger Entry`
				(name, item_code, warehouse, company, posting_date, actual_qty, stock_value_difference, voucher_type)
			VALUES ('hidden','Private','W','C','2025-01-02',-500,-9999,'Delivery Note');
		""")
		self.records["Bin"].extend([dict(item_code="Private", warehouse="W"),
			dict(item_code="I", warehouse="Secret"), dict(item_code="I", warehouse="Elsewhere")])
		self.records["Warehouse"].append(dict(name="Elsewhere", company="D", is_group=0))
		for exporting in (0, 1):
			r = self.request(exporting=exporting)
			p, = r["positions"]
			self.assertEqual((p["abc_company"], p["stock_value"]), ("A", 6))
			self.assertFalse(r["transfers"])
			for name in ("Secret", "Private", "Elsewhere"):
				self.assertNotIn(name, str(r))

	def test_company_specific_item_restriction(self):
		meta = self.fw.get_meta.side_effect
		def get_meta(dt):
			m = meta(dt)
			m.has_field = lambda field: dt == "Item"
			return m
		self.fw.get_meta.side_effect = get_meta
		module = Mock()
		module.get_restriction_criterion.return_value = "scope"
		def with_scope(dt, filters, **opts):
			if dt == "Item":
				self.assertEqual(filters, [dict(is_stock_item=1), "scope"])
				return []
			return self.allowed(dt, filters, **opts)
		self.fw.get_list.side_effect = with_scope
		with patch.dict(sys.modules, {"erpnext.stock.doctype.company_restriction.company_restriction": module}):
			self.assertFalse(self.request()["positions"])
			module.get_restriction_criterion.assert_called_once_with("Item", ["C"])

	def test_no_history_before_first_posting(self):
		self.assertFalse(self.request(start="2024-12-01", end="2024-12-29")["positions"])

	def test_hidden_stock_entry_is_not_used(self):
		self.db.execute("UPDATE `tabStock Ledger Entry` SET voucher_type='Stock Entry', voucher_no='SE' WHERE name='4'")
		self.fields["Stock Entry"] = "purpose is_opening is_return"
		self.fields["Stock Entry Detail"] = "s_warehouse t_warehouse"
		with self.assertRaises(PermissionError):
			self.request()

	def test_live_warehouse_access_changes_allocation(self):
		self.db.executescript("""
			INSERT INTO tabWarehouse VALUES ('Donor','Donor',0,'C',0,0,NULL);
			INSERT INTO tabBin (item_code, warehouse, actual_qty, stock_value) VALUES ('I','Donor',10,20);
			UPDATE tabBin SET actual_qty=-3 WHERE warehouse='W';
		""")
		self.records["Bin"].append(dict(item_code="I", warehouse="Donor"))
		self.records["Warehouse"].append(dict(name="Donor", company="C", is_group=0))
		self.assertTrue(self.request()["transfers"])
		self.records["Warehouse"].pop()
		r = self.request(exporting=1)
		self.assertFalse(r["transfers"])
		self.assertTrue(r["procurement"])
		self.assertNotIn("Donor", str(r))

	def test_explicit_document_check_overrides_list_visibility(self):
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != "I"
		with self.assertRaises(PermissionError):
			self.request(item_code="I")

	def test_time_and_demand_grain(self):
		self.fw.utils.now.return_value = "2025-01-03 14:30:01.123456"
		with self.assertRaises(ValueError):
			self.request(period="yearly")
		d = self.request(period="monthly")
		self.assertEqual(d["as_of"], "2025-01-03 14:30:01")
		self.assertIsNone(d["positions"][0]["xyz"])
		self.assertEqual(d["positions"][0]["period_count"], 1)
		self.assertTrue(d["warnings"])

	def test_procurement_price_permissions(self):
		self.db.executescript("""
			UPDATE tabBin SET actual_qty=-8;
			UPDATE `tabStock Ledger Entry` SET voucher_no='R', voucher_detail_no='L' WHERE name='2';
			CREATE TABLE `tabPurchase Receipt` (name,company,docstatus,is_return);
			INSERT INTO `tabPurchase Receipt` VALUES ('R','C',1,0);
			CREATE TABLE `tabPurchase Receipt Item` (name,parent,item_code,warehouse,stock_uom,base_net_rate,conversion_factor);
			INSERT INTO `tabPurchase Receipt Item` VALUES ('L','R','I','W','kg',30,3);
		""")
		self.fields["Purchase Receipt Item"] = "item_code warehouse stock_uom base_net_rate conversion_factor"
		self.records["Purchase Receipt"] = [dict(name="R")]
		def line():
			return self.request(start="2024-12-30", exporting=1)["procurement"][0]
		self.assertEqual(line()["estimated_cost"], 10 * line()["qty"])
		self.records["Purchase Receipt"].clear()
		self.assertIsNone(line()["estimated_cost"])
		self.records["Purchase Receipt"] = [dict(name="R")]
		self.fields["Purchase Receipt Item"] = "item_code warehouse"
		self.assertIsNone(line()["estimated_cost"])
		self.denied.add(("Purchase Receipt", "read"))
		self.assertIsNone(line()["estimated_cost"])

	def test_stock_invoice_evidence_and_unreliable_rates(self):
		self.db.executescript("""
			UPDATE tabBin SET actual_qty=-8;
			UPDATE `tabStock Ledger Entry` SET voucher_type='Purchase Invoice', voucher_no='P',
				voucher_detail_no=NULL WHERE name='2';
			CREATE TABLE `tabPurchase Invoice` (name,company,docstatus,is_return,update_stock);
			INSERT INTO `tabPurchase Invoice` VALUES ('P','C',1,0,1);
			CREATE TABLE `tabPurchase Invoice Item` (name,parent,item_code,warehouse,stock_uom,base_net_rate,conversion_factor);
			INSERT INTO `tabPurchase Invoice Item` VALUES ('A','P','I','W','kg',25,2);
		""")
		self.fields["Purchase Invoice Item"] = "item_code warehouse stock_uom base_net_rate conversion_factor"
		self.records["Purchase Invoice"] = [dict(name="P")]

		def line():
			return self.request(start="2024-12-30", exporting=1)["procurement"][0]

		self.assertEqual(line()["net_unit_price"], 12.5)
		self.assertIn("Purchase Invoice", line()["price_source"])
		for change in ("update_stock=0", "is_return=1", "docstatus=2", "company='D'"):
			self.db.execute(f"UPDATE `tabPurchase Invoice` SET {change}")
			self.assertIsNone(line()["estimated_cost"])
			self.db.execute("UPDATE `tabPurchase Invoice` SET update_stock=1,is_return=0,docstatus=1,company='C'")
		for rate, factor in [(None, 1), (-1, 1), (0, 1), (25, None), (25, 0), (25, -1)]:
			self.db.execute("UPDATE `tabPurchase Invoice Item` SET base_net_rate=?,conversion_factor=?", (rate, factor))
			self.assertIsNone(line()["estimated_cost"])
		self.db.execute("INSERT INTO `tabPurchase Invoice Item` VALUES ('B','P','I','W','kg',30,2)")
		self.assertIsNone(line()["estimated_cost"])
		self.db.execute("UPDATE `tabStock Ledger Entry` SET voucher_detail_no='B' WHERE name='2'")
		self.assertEqual(line()["net_unit_price"], 15)
		self.records["Purchase Invoice"].clear()
		self.assertIsNone(line()["estimated_cost"])

	def test_read_only_procurement_audit(self):
		from asysia_inventory.tests.site_check import procurement

		self.db.execute("UPDATE tabBin SET actual_qty=-8")
		check = procurement("C", "2025-01-01", "2025-01-03")
		self.assertEqual((check["purchases"], check["priced"]), (1, 0))
		self.assertEqual(check["price_evidence"], {"No matching stock purchase in period": 1})
		self.fw.session.user = "Guest"
		with self.assertRaises(PermissionError):
			procurement("C", "2025-01-01", "2025-01-03")

	def test_v15_permissions_and_form_export(self):
		from asysia_inventory.tests.test_compatibility import legacy_schema

		legacy_schema(self)
		self.fw.db.get_single_value.return_value = None
		self.fields["Stock Reservation Entry"] = " ".join(self.schema["Stock Reservation Entry"])
		self.records["Stock Reservation Entry"] = [dict(company="C", docstatus=1, item_code="I", warehouse="W",
			voucher_type="Sales Order", reserved_qty=5, delivered_qty=2)]
		self.db.execute("UPDATE tabBin SET reserved_stock=3")
		self.denied.add(("Stock Ledger Entry", "export"))
		p, = self.request(exporting="0")["positions"]
		self.assertEqual(p["protected_reservations"], 3)
		self.assertFalse(p["reservation_conflict"])
		with self.assertRaises(PermissionError):
			self.request(exporting="1")
		with self.assertRaises(ValueError):
			self.request(exporting="01")

	def test_v15_request_scoped_headers(self):
		from asysia_inventory.api import protect_response

		self.fw.local.response_headers = None
		response = Mock(headers={})
		protect_response(None, response)
		self.assertEqual(response.headers, {})
		self.request()
		protect_response(None, response)
		self.assertEqual(response.headers["Cache-Control"], "private, no-store")

	def test_hidden_reservation_usage_never_downgrades(self):
		self.fields["Stock Reservation Entry"] = "item_code warehouse voucher_type reserved_qty delivered_qty"
		self.db.execute("UPDATE tabBin SET reserved_stock=3")
		result = self.request()
		self.assertTrue(result["positions"][0]["reservation_conflict"])
		self.assertFalse(result["positions"][0]["eligible"])
		self.assertTrue(any("Reservation details unavailable" in w for w in result["warnings"]))

	def test_document_veto_covers_unfiltered_scope_and_export(self):
		for denied in ("G", "I", "W"):
			self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != denied
			for export in (0, 1):
				result = self.request(exporting=export)
				for key in ("positions", "transfers", "procurement", "consolidated"):
					self.assertEqual(result[key], [])

	def test_ledger_and_bin_controller_vetoes(self):
		self.fw.get_hooks.return_value = {"Stock Ledger Entry": ["custom.permission"]}
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != "4"
		with self.assertRaises(PermissionError):
			self.request(exporting=1)
		self.fw.get_hooks.return_value = {"*": ["custom.permission"]}
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != "fixture"
		self.assertEqual(self.request()["positions"], [])

	def test_denied_derived_inputs(self):
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != "PO"
		self.assertEqual(self.request()["positions"][0]["incoming_qty"], 0)
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: doc != "kg"
		with self.assertRaises(PermissionError):
			self.request()
		self.fw.has_permission.side_effect = None
		self.fw.has_permission.return_value = True
		for dt in ("Stock Ledger Entry", "Company", "UOM"):
			with patch.dict(self.fields, {dt: ""}), self.assertRaises(PermissionError):
				self.request()

	def test_read_only_request_including_export(self):
		statements = []
		self.db.set_trace_callback(statements.append)
		self.db.execute("PRAGMA query_only=ON")
		for export in (0, 1):
			self.assertTrue(self.request(exporting=export)["positions"])
		self.assertTrue(any("LIMIT 250001" in s for s in statements))
		self.assertTrue(all(s.strip().startswith(("SELECT", "PRAGMA")) for s in statements))
		self.fw.db.commit.assert_not_called()
		self.fw.db.set_value.assert_not_called()

	def test_denied_user_and_control_character_filters(self):
		for identity in ("", "Guest", None):
			self.fw.session.user = identity
			with self.assertRaises(PermissionError):
				self.request(exporting="1")
		self.fw.session.user = "analyst"
		for field in ("item_code", "warehouse", "company", "item_group"):
			with self.assertRaises(ValueError):
				self.request(**{field: "abc\rdef"})
		self.fw.get_list.assert_not_called()

	def test_restricted_positions_filtered_before_sql_limit(self):
		self.db.execute("""INSERT INTO `tabStock Ledger Entry`
			(name,item_code,warehouse,company,posting_date,actual_qty,voucher_type)
			VALUES ('hidden','Other','W','C','2025-01-02',999,'Delivery Note')""")
		with patch("asysia_inventory.services.dashboard.MAX_MOVEMENTS", 1):
			self.assertEqual(len(self.request()["positions"]), 1)
			with self.assertRaises(ValueError):
				self.request(start="2024-12-30")

	def test_company_switch_recomputes_scope(self):
		self.records["Company"].append(dict(name="D", default_currency="EUR"))
		self.records["Warehouse"].append(dict(name="X", company="D", is_group=0))
		self.records["Bin"].append(dict(item_code="I", warehouse="X"))
		self.db.executescript("""
			INSERT INTO tabWarehouse VALUES ('X','X',0,'D',0,0,NULL);
			INSERT INTO tabBin(item_code,warehouse,actual_qty,stock_value) VALUES ('I','X',100,99001);
			UPDATE tabBin SET actual_qty=-3 WHERE warehouse='W';
		""")
		c = self.request()
		d = self.request(company="D", exporting=1)
		self.assertEqual((c["currency"], d["currency"]), ("USD", "EUR"))
		self.assertEqual(d["positions"][0]["stock_value"], 99001)
		self.assertNotIn("99001", str(c))
		self.assertFalse(c["transfers"])
		self.assertTrue(c["procurement"])
		self.assertFalse(d["procurement"])
		with self.assertRaises(PermissionError):
			self.request(company="C", warehouse="X", exporting=1)

	def test_guest_live_probe_restores_identity(self):
		from asysia_inventory.tests.security_check import _as_user, guest

		self.fw.session.user = "Administrator"
		self.fw.set_user.side_effect = lambda name: setattr(self.fw.session, "user", name)
		self.assertEqual(guest()["guest_export"], "denied")
		self.assertEqual(self.fw.session.user, "Administrator")
		with self.assertRaises(RuntimeError), _as_user(self.fw, "Guest"):
			raise RuntimeError("interrupted")
		self.assertEqual(self.fw.session.user, "Administrator")
		self.fw.session.user = "analyst"
		with self.assertRaises(AssertionError):
			guest()

	def test_isolated_bench_scenario(self):
		from asysia_inventory.tests.security_check import isolated

		self.fw.session.user = "Administrator"
		self.fw.set_user.side_effect = lambda name: setattr(self.fw.session, "user", name)
		self.fw.db.get_value.side_effect = lambda dt, name, field: "C" if dt == "Warehouse" else True
		self.fw.get_roles.side_effect = lambda: [] if self.fw.session.user == "outside" else ["Stock User"]
		self.fw.has_permission.side_effect = lambda dt, action, doc=None: (
			action != "write" and (self.fw.session.user != "reader" or
								  (action != "export" and dt != "Purchase Receipt")))
		self.db.executescript("""
			UPDATE tabBin SET actual_qty=6, reserved_stock=2, reserved_qty=2;
			UPDATE tabItem SET safety_stock=10;
			DELETE FROM `tabPurchase Order Item`;
			DELETE FROM `tabStock Ledger Entry` WHERE name!='2';
			UPDATE `tabStock Ledger Entry` SET voucher_no='R',voucher_detail_no='L',actual_qty=6;
			CREATE TABLE `tabPurchase Receipt` (name,company,docstatus,is_return);
			INSERT INTO `tabPurchase Receipt` VALUES ('R','C',1,0);
			CREATE TABLE `tabPurchase Receipt Item` (name,parent,item_code,warehouse,stock_uom,base_net_rate,conversion_factor);
			INSERT INTO `tabPurchase Receipt Item` VALUES ('L','R','I','W','kg',20,2);
			PRAGMA query_only=ON;
		""")
		self.fields["Purchase Receipt Item"] = "item_code warehouse stock_uom base_net_rate conversion_factor"
		self.records["Purchase Receipt"] = [dict(name="R")]
		self.records["Stock Reservation Entry"] = [dict(company="C", docstatus=1, item_code="I", warehouse="W",
			voucher_type="Sales Order", reserved_qty=2, delivered_qty=0, transferred_qty=0, consumed_qty=0)]
		args = ("C", "W", "I", "D", "X", "J", "outside", "reader", "buyer", "2024-12-30")
		self.assertEqual(isolated(*args)["isolation"], "PASS")
		self.records["Stock Reservation Entry"].clear()
		with self.assertRaises(AssertionError):
			isolated(*args)
		self.assertEqual(self.fw.session.user, "Administrator")
