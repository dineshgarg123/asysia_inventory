"""Exercise the actual SELECTs with both reservation schemas and WIP locations."""

import sys
import tomllib
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from asysia_inventory import hooks
from asysia_inventory.services import compatibility as compat
from asysia_inventory.services.analysis import current
from asysia_inventory.services.planning import reservations
from asysia_inventory.tests import test_services


def legacy_schema(case):
	sys.modules["frappe"].__version__ = "15.131.0"
	sys.modules["erpnext"].__version__ = "15.129.0"
	case.schema["Company"].remove("default_wip_warehouse")
	case.schema["Item"].remove("restrict_to_companies")
	case.schema["Manufacturing Settings"] = {"default_wip_warehouse"}
	case.schema["Stock Reservation Entry"].difference_update({"consumed_qty", "transferred_qty"})
	case.db.executescript("""
		ALTER TABLE tabCompany DROP COLUMN default_wip_warehouse;
		ALTER TABLE `tabStock Reservation Entry` DROP COLUMN consumed_qty;
		ALTER TABLE `tabStock Reservation Entry` DROP COLUMN transferred_qty;
	""")


class CompatibilityTests(TestCase):
	def setUp(self):
		test_services.ServiceTests.setUp(self)
		self.fw = sys.modules["frappe"]
		self.erp = sys.modules["erpnext"]

	def test_v15_single_wip_and_work_order(self):
		legacy_schema(self)
		value = self.fw.db.get_single_value
		for setting, eligible in (("W", False), (None, True), ("W' OR 1=1 --", True)):
			value.return_value = setting
			self.assertEqual(current("C", "2025-01-01")["positions"][0]["eligible"], eligible)
			value.assert_called_with("Manufacturing Settings", "default_wip_warehouse")
		self.db.execute("INSERT INTO `tabWork Order` VALUES ('C','W',1,'In Process')")
		self.assertFalse(current("C", "2025-01-01")["positions"][0]["eligible"])

	def test_v15_delivered_only(self):
		legacy_schema(self)
		self.db.executescript("""
			INSERT INTO `tabStock Reservation Entry` VALUES
				('C','I','W','Sales Order',7,3,1), ('C','I','W','Sales Order',2,2,1),
				('C','I','W','Sales Order',5,0,2), ('D','I','W','Sales Order',9,0,1);
		""")
		self.assertEqual(reservations("C", "W", "I"), {("I", "W"): {"Sales Order": 4}})
		self.assertEqual(reservations("C", "Other"), {})

	def test_v16_v17_company_wip_and_reservations(self):
		self.db.executescript("""
			INSERT INTO tabCompany VALUES ('C','W'), ('D','Other');
			INSERT INTO `tabStock Reservation Entry` VALUES ('C','I','W','Sales Order',9,1,2,3,1);
			UPDATE tabBin SET reserved_stock=3;
		""")
		for major in ("16.63.0", "17.0.0-dev"):
			self.fw.__version__ = self.erp.__version__ = major
			row = current("C", "2025-01-01")["positions"][0]
			self.assertEqual(row["protected_reservations"], 3)
			self.assertFalse(row["eligible"])
			self.assertFalse(row["reservation_conflict"])
		self.fw.db.get_single_value.assert_not_called()

	def test_missing_modern_fields_never_select_legacy_model(self):
		for field in ("consumed_qty", "transferred_qty", "delivered_qty", "reserved_qty"):
			with patch.dict(self.schema, {"Stock Reservation Entry": self.schema["Stock Reservation Entry"] - {field}}):
				with self.assertRaisesRegex(compat.UnsupportedSchema, field):
					reservations("C")
		self.schema["Company"].clear()
		with self.assertRaisesRegex(compat.UnsupportedSchema, "default_wip"):
			current("C", "2025-01-01")
		self.schema["Item"].clear()
		with self.assertRaisesRegex(compat.UnsupportedSchema, "restrict_to_companies"):
			compat.item_filters(self.fw, {}, "C")

	def test_incomplete_legacy_and_custom_schema_rejected(self):
		legacy_schema(self)
		self.schema["Manufacturing Settings"].clear()
		with self.assertRaisesRegex(compat.UnsupportedSchema, "default_wip"):
			current("C", "2025-01-01")
		self.schema["Stock Reservation Entry"].add("consumed_qty")
		with self.assertRaisesRegex(compat.UnsupportedSchema, "Unexpected"):
			reservations("C")

	def test_unknown_and_mixed_majors(self):
		for fw, erp in (("15", "16"), ("18", "18"), ("14", "14")):
			self.fw.__version__, self.erp.__version__ = fw, erp
			with self.assertRaises(compat.UnsupportedSchema):
				compat.major_version()

	def test_site_check(self):
		from asysia_inventory.tests.test_dashboard import DEFAULTS

		self.fw.get_single.return_value = DEFAULTS
		self.fw.db.get_table_columns.side_effect = lambda dt: self.schema[dt]
		for dt, fields in compat.REQUIRED_SCHEMA.items():
			self.schema.setdefault(dt, set()).update(fields.split())
		self.assertEqual(compat.check_site()["wip_source"], "Company")
		legacy_schema(self)
		self.assertEqual(compat.check_site()["usage_fields"], ("delivered_qty",))
		self.fw.db.get_table_columns.side_effect = lambda dt: self.schema[dt] - {"reserved_stock"}
		with self.assertRaisesRegex(compat.UnsupportedSchema, "Missing database columns on Bin"):
			compat.check_site()
		self.fw.db.get_table_columns.side_effect = lambda dt: self.schema[dt]
		self.schema["Stock Ledger Entry"].remove("posting_datetime")
		with self.assertRaisesRegex(compat.UnsupportedSchema, "posting_datetime"):
			compat.check_site()

	def test_package_contract(self):
		config = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text())
		self.assertEqual(config["project"]["requires-python"], ">=3.11")
		self.assertEqual(hooks.required_apps, ["erpnext"])
		self.assertEqual(set(config["tool"]["bench"]["frappe-dependencies"]), {"frappe", "erpnext"})
