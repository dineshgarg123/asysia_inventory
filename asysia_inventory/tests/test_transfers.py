from unittest import TestCase

from asysia_inventory.analytics.engine import Policy, analyze
from asysia_inventory.tests.test_history import END, SALE, START

BIN = dict(company="C", item_code="I", warehouse="A", stock_uom="kg",
		   actual_qty=12, safety_stock=2, reserved_qty=2, reserved_stock=1)


class TransferTests(TestCase):
	def test_priority_and_conservation(self):
		bins = [BIN, dict(BIN, warehouse="B", actual_qty=1), dict(BIN, warehouse="C", actual_qty=-3)]
		r = analyze(START, END, bins, [], [])
		self.assertEqual(r, analyze(START, END, reversed(bins), [], []))
		self.assertEqual([(m["target"], m["qty"]) for m in r["transfers"]], [("C", 7), ("B", 1)])
		self.assertEqual(r["procurement"][0]["qty"], 2)

	def test_protection(self):
		bins = [BIN, dict(BIN, warehouse="B", actual_qty=-5)]
		r = analyze(START, END, bins, [], [dict(BIN, **SALE)], policy=Policy(target_days=5))
		self.assertEqual(r["transfers"][0]["qty"], 3)
		self.assertEqual(r["positions"][0]["abc_company"], "A")
		self.assertEqual(r["positions"][0]["xyz"], "Z")

	def test_exclusions(self):
		for change in (dict(item_disabled=1), dict(is_rejected_warehouse=1), dict(stock_uom="g"),
					   dict(item_code="J"), dict(actual_qty=None)):
			r = analyze(START, END, [dict(BIN, **change), dict(BIN, warehouse="B", actual_qty=0)], [], [])
			self.assertFalse(r["transfers"])
		for other in (BIN, dict(BIN, company="D")):
			with self.assertRaises(ValueError):
				analyze(START, END, [BIN, other], [], [])

	def test_policy_and_scope(self):
		for invalid in (dict(target_days=-1), dict(a=1), dict(x=float("nan")), dict(review_days=0)):
			with self.assertRaises(ValueError):
				Policy(**invalid)
		with self.assertRaises(ValueError):
			analyze(END, START, [], [], [])
		with self.assertRaises(ValueError):
			analyze(START, END, [BIN], [], [dict(SALE, company="D")])

	def test_multiple_sources(self):
		bins = [BIN, dict(BIN, warehouse="B"), dict(BIN, warehouse="C", actual_qty=-10)]
		r = analyze(START, END, bins, [], [])
		self.assertEqual([(m["source"], m["qty"]) for m in r["transfers"]], [("A", 8), ("B", 6)])
		self.assertFalse(r["procurement"])
