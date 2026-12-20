"""Exercise the actual SELECTs with a minimal in-memory SQLite fixture."""

import re
import sqlite3
import sys
from types import ModuleType
from unittest import TestCase
from unittest.mock import Mock, patch

from pypika import MySQLQuery, Table
from pypika.queries import Joiner, QueryBuilder

from asysia_inventory.services.analysis import current, historical


class SQLiteQuery:
	"""Exercise Frappe Query Builder expressions against SQLite in fast unit tests."""

	def __init__(self, query, db):
		self.query, self.db = query, db

	def __getattr__(self, name):
		value = getattr(self.query, name)
		if not callable(value):
			return value

		def call(*args, **kwargs):
			args = [arg.query if isinstance(arg, SQLiteQuery) else arg for arg in args]
			result = value(*args, **kwargs)
			return SQLiteQuery(result, self.db) if isinstance(result, (Joiner, QueryBuilder)) else result

		return call

	def run(self, as_dict=False):
		rows = self.db.execute(self.query.get_sql()).fetchall()
		return [dict(row) for row in rows] if as_dict else rows


class SQLiteFrappeQueryBuilder:
	def __init__(self, db):
		self.db = db

	def DocType(self, name):
		return Table("tab" + name)

	def from_(self, table):
		return SQLiteQuery(MySQLQuery.from_(table), self.db)


class ServiceTests(TestCase):
	def setUp(self):
		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		self.db = db
		db.row_factory = sqlite3.Row
		db.executescript("""
			CREATE TABLE `tabStock Ledger Entry` (
				name, item_code, warehouse, company, posting_date, posting_time, posting_datetime,
				creation, voucher_type, voucher_no, voucher_detail_no, actual_qty,
				qty_after_transaction, valuation_rate, stock_value, stock_value_difference,
				is_adjustment_entry, stock_uom, is_cancelled
			);
			INSERT INTO `tabStock Ledger Entry`
				(name, item_code, warehouse, company, posting_date, actual_qty,
				 qty_after_transaction, stock_value, stock_value_difference, voucher_type, is_cancelled)
			VALUES ('1','I','W','C','2024-12-30',1,1,2,2,'Purchase Receipt',0),
				   ('2','I','W','C','2024-12-31',4,5,10,8,'Purchase Receipt',0),
				   ('3','I','W','C','2024-12-31',9,14,28,18,'Purchase Receipt',1),
				   ('4','I','W','C','2025-01-02',-2,3,6,-4,'Delivery Note',0),
				   ('5','I','W','D','2024-12-31',9,14,28,18,'Purchase Receipt',0);
			CREATE TABLE `tabStock Entry` (name, purpose, is_opening, is_return);
			CREATE TABLE `tabStock Entry Detail` (name, parent, s_warehouse, t_warehouse);
			CREATE TABLE tabBin (item_code, warehouse, actual_qty, projected_qty, ordered_qty,
				planned_qty, indented_qty, reserved_qty, reserved_stock, reserved_qty_for_production, reserved_qty_for_production_plan, reserved_qty_for_sub_contract,
				valuation_rate, stock_value);
			INSERT INTO tabBin (item_code, warehouse, actual_qty, valuation_rate, stock_value) VALUES ('I','W',3,2,6);
			CREATE TABLE tabWarehouse (name, warehouse_name, disabled, company, is_group, is_rejected_warehouse, warehouse_type);
			INSERT INTO tabWarehouse VALUES ('W','W',0,'C',0,0,NULL);
			CREATE TABLE tabUOM (name, must_be_whole_number);
			INSERT INTO tabUOM VALUES ('kg',0);
			CREATE TABLE tabCompany (name, default_wip_warehouse);
			CREATE TABLE `tabWork Order` (company, wip_warehouse, docstatus, status);
			CREATE TABLE `tabStock Reservation Entry` (company, item_code, warehouse, voucher_type,
				reserved_qty, delivered_qty, transferred_qty, consumed_qty, docstatus);
			CREATE TABLE tabItem (name, item_name, item_group, stock_uom, disabled, safety_stock,
				lead_time_days, min_order_qty, is_stock_item);
			INSERT INTO tabItem VALUES ('I','I','G','kg',0,1,4,0,1);
			CREATE TABLE `tabPurchase Order` (name, company, docstatus, status);
			INSERT INTO `tabPurchase Order` VALUES ('PO','C',1,'To Receive'), ('X','C',1,'Closed');
			CREATE TABLE `tabPurchase Order Item` (name, parent, item_code, warehouse, schedule_date,
				qty, received_qty, conversion_factor, delivered_by_supplier);
			INSERT INTO `tabPurchase Order Item` VALUES
				('a','PO','I','W','2025-01-04',3,1,2,0), ('b','X','I','W','2025-01-04',9,0,1,0);
		""")

		def query(sql, params, as_dict):
			sql = re.sub(r"%\((\w+)\)s", r":\1", sql)
			return [dict(row) for row in db.execute(sql, {k: str(v) if hasattr(v, "isoformat") else v for k, v in params.items()})]

		self.schema = {
			"Company": {"default_wip_warehouse"},
			"Work Order": {"company", "status", "wip_warehouse"},
			"Item": {"restrict_to_companies"},
			"Stock Reservation Entry": {"item_code", "warehouse", "voucher_type", "company",
										"reserved_qty", "delivered_qty", "transferred_qty", "consumed_qty"},
		}
		frappe = Mock(__version__="17.0.0-dev")
		frappe.qb = SQLiteFrappeQueryBuilder(db)
		frappe.get_meta.side_effect = lambda dt: Mock(has_field=lambda key: key in self.schema.get(dt, ()))
		self.enterContext(patch.dict(sys.modules, {"erpnext": Mock(__version__="17.0.0-dev")}))
		frappe.db.sql = query
		frappe.utils.today.return_value = "2025-01-03"
		from datetime import date

		frappe.utils.getdate.side_effect = lambda value: date.fromisoformat(str(value))
		query_builder = ModuleType("frappe.query_builder")
		functions = ModuleType("frappe.query_builder.functions")
		from pypika import functions as pypika_functions

		functions.Coalesce = pypika_functions.Coalesce
		functions.Sum = pypika_functions.Sum
		self.enterContext(patch.dict(sys.modules, {
			"frappe": frappe,
			"frappe.utils": frappe.utils,
			"frappe.query_builder": query_builder,
			"frappe.query_builder.functions": functions,
		}))

	def test_pipeline(self):
		result = current("C", "2025-01-01")
		p, = result["positions"]
		self.assertEqual(p["history"]["opening_qty"], 5)
		self.assertEqual(p["history"]["average_value"], 22 / 3)
		self.assertEqual(p["incoming_qty"], 4)
		self.assertEqual(p["shortage_qty"], 0)

	def test_filters(self):
		args = ("C", "2025-01-01", "2025-01-03")
		self.assertEqual(historical(*args, "W", "I")[("I", "W")]["gross_qty"], 2)
		self.assertEqual(historical(*args, "W", "' OR 1=1 --"), {})


	def test_site_check_on_fixture(self):
		from asysia_inventory.tests.site_check import verify

		self.assertEqual(verify("C", 3)["unknown_closes"], 0)
		with self.assertRaises(AssertionError):
			verify("D", 3)

	def test_live_context(self):
		self.db.executescript("""
			UPDATE tabUOM SET must_be_whole_number=1;
			UPDATE tabBin SET reserved_stock=3, reserved_qty=2, reserved_qty_for_sub_contract=1;
			INSERT INTO `tabStock Reservation Entry` VALUES
				('C','I','W','Sales Order',5,1,1,1,1),
				('C','I','W','Work Order',1,0,0,0,1),
				('C','I','W','Work Order',9,0,0,0,2),
				('D','I','W','Work Order',9,0,0,0,1);
			INSERT INTO `tabWork Order` VALUES ('C','W',1,'In Process');
		""")
		row = current("C", "2025-01-01", "W", "I")["positions"][0]
		self.assertTrue(row["must_be_whole_number"])
		self.assertFalse(row["eligible"])
		self.assertFalse(row["reservation_conflict"])
		self.assertEqual(row["protected_reservations"], 4)
		self.db.execute("UPDATE `tabWork Order` SET status='Completed'")
		self.assertTrue(current("C", "2025-01-01")["positions"][0]["eligible"])
		self.db.execute("INSERT INTO tabCompany VALUES ('C','W')")
		self.assertFalse(current("C", "2025-01-01")["positions"][0]["eligible"])
