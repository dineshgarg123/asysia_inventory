from unittest import TestCase

from asysia_inventory.analytics.engine import Policy, analyze
from asysia_inventory.analytics.planning import WarehouseRules, protected
from asysia_inventory.tests.test_history import END, START
from asysia_inventory.tests.test_transfers import BIN


def plan(donor, destination, rules=None):
	rules = rules or WarehouseRules()
	return analyze(START, END, [donor, destination], [], [], policy=Policy(warehouses=rules))


DONOR = dict(BIN, actual_qty=7, safety_stock=2.2, must_be_whole_number=True)
TARGET = dict(DONOR, warehouse="B", actual_qty=1)


class PlanningTests(TestCase):
	def test_whole_and_fractional(self):
		r = plan(DONOR, TARGET)
		self.assertEqual(r["transfers"][0]["qty"], 2)
		self.assertEqual(r["procurement"][0]["qty"], 2)
		self.assertAlmostEqual(r["positions"][1]["shortage_qty"], 3.2)
		r = plan(dict(DONOR, must_be_whole_number=False), dict(TARGET, must_be_whole_number=False))
		self.assertAlmostEqual(r["transfers"][0]["qty"], 2.8)
		self.assertAlmostEqual(r["procurement"][0]["qty"], .4)

	def test_no_fractional_pooling_or_reuse(self):
		bins = [DONOR, dict(DONOR, warehouse="D", actual_qty=5), TARGET, dict(TARGET, warehouse="C")]
		r = analyze(START, END, bins, [], [])
		self.assertEqual([m["qty"] for m in r["transfers"]], [2])
		self.assertEqual([m["qty"] for m in r["procurement"]], [2, 4])

	def test_directional_rules(self):
		r = plan(DONOR, TARGET, WarehouseRules(sources=[], destinations=["B"]))
		self.assertFalse(r["transfers"])
		self.assertEqual(r["procurement"][0]["qty"], 4)
		r = plan(DONOR, TARGET, WarehouseRules(destinations=["A"]))
		self.assertFalse(r["transfers"] or r["procurement"])
		r = plan(DONOR, TARGET, WarehouseRules(sources=["A"], destinations=["B"], restricted=["A"]))
		self.assertFalse(r["transfers"])
		with self.assertRaises(ValueError):
			WarehouseRules(sources="AB")

	def test_protected_locations_cannot_be_overridden(self):
		for change in (dict(warehouse_type="Work In Progress"), dict(warehouse_name="WIP - RM"),
					   dict(is_wip=1), dict(is_rejected_warehouse=1), dict(warehouse_disabled=1),
					   dict(is_restricted=1), dict(must_be_whole_number=None)):
			r = plan(dict(DONOR, **change), TARGET, WarehouseRules(sources=["A"]))
			self.assertFalse(r["transfers"])
			r = plan(DONOR, dict(TARGET, **change), WarehouseRules(destinations=["B"]))
			self.assertFalse(r["transfers"] or r["procurement"])

	def test_reservation_overlap(self):
		row = dict(DONOR, reserved_qty=3, reserved_qty_for_production=1, reserved_qty_for_production_plan=2,
				   reserved_qty_for_sub_contract=1, reserved_stock=7,
				   reservations_by_type={"Sales Order": 2, "Work Order": 4, "Subcontracting Inward Order": 1})
		self.assertEqual(protected(row), 11)
		self.assertFalse(plan(row, TARGET)["transfers"])
		self.assertEqual(protected(dict(BIN, reserved_qty=-1, reserved_qty_for_production=3)), 3)

	def test_stale_reservation_evidence(self):
		r = plan(dict(DONOR, reservations_by_type={}), TARGET)
		self.assertTrue(r["positions"][0]["reservation_conflict"])
		self.assertFalse(r["transfers"])
