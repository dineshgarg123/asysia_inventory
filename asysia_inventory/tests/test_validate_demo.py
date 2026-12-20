from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from unittest import TestCase

from asysia_inventory.tests import test_services, validate_demo


class DemoTests(TestCase):
	def test_read_only_run(self):
		test_services.ServiceTests.setUp(self)
		output = StringIO()
		with redirect_stdout(output):
			validate_demo.run(company="C", start=date(2025, 1, 1), end=date(2025, 1, 2))
		report = output.getvalue()
		self.assertIn("discrepancies none", report)
		self.assertIn("PASS", report)
		self.assertIn("Reference comparison omitted", report)
		self.assertIn("Net consumption 4.00", report)
		self.assertIn("peak RSS", report)

	def test_double_allocation(self):
		common = dict(eligible=True, company="C", stock_uom="kg", target_qty=2)
		positions = {
			("I", "A"): dict(common, available_qty=5, shortage_qty=0),
			("I", "B"): dict(common, available_qty=0, shortage_qty=2),
			("I", "C"): dict(common, available_qty=0, shortage_qty=2),
		}
		move = dict(company="C", item_code="I", stock_uom="kg", source="A", qty=2)
		result = dict(transfers=[dict(move, target=w) for w in "BC"], procurement=[])
		audit = validate_demo.Audit()
		validate_demo.check_plans(audit, result, positions)
		self.assertEqual(audit.failures, {"donor overallocated": 1})

	def test_later_posting_is_separate(self):
		test_services.ServiceTests.setUp(self)
		output = StringIO()
		with redirect_stdout(output):
			validate_demo.run(company="C", start=date(2024, 12, 30), end=date(2024, 12, 31))
		report = output.getvalue()
		self.assertIn("later postings 1", report)
		self.assertIn("closing 10.00 | subsequent signed change -4.00", report)
		self.assertIn("discrepancies none", report)
		self.assertIn("Net consumption 0.00", report)

	def test_unused_donor(self):
		common = dict(eligible=True, company="C", stock_uom="kg", target_qty=2)
		positions = {
			("I", "A"): dict(common, available_qty=5, shortage_qty=0),
			("I", "B"): dict(common, available_qty=0, shortage_qty=2),
		}
		order = dict(company="C", item_code="I", stock_uom="kg", warehouse="B", qty=2)
		audit = validate_demo.Audit()
		validate_demo.check_plans(audit, dict(transfers=[], procurement=[order]), positions)
		self.assertEqual(audit.failures, {"unused transfer before buy": 1})

	def test_unknown_opening_still_requires_review(self):
		test_services.ServiceTests.setUp(self)
		ref = dict(items=1, positions=1, entries=2, days=2, warehouses=1, closing=10, gross=0)
		ref.update({"transfer in": 0, "transfer out": 0})
		for voucher, status in (("Purchase Receipt", "PASS"), ("Stock Reconciliation", "REVIEW")):
			self.db.execute("UPDATE `tabStock Ledger Entry` SET voucher_type=? WHERE name='1'", (voucher,))
			output = StringIO()
			with redirect_stdout(output):
				validate_demo.run(company="C", start=date(2024, 12, 30), end=date(2024, 12, 31), reference=ref)
			self.assertIn("discrepancies none", output.getvalue())
			self.assertIn(status, output.getvalue().splitlines())

	def test_rejects_invalid_scope_and_references(self):
		with self.assertRaises(ValueError):
			validate_demo.run(company=" ", start=date(2025, 1, 1), end=date(2025, 1, 1))
		with self.assertRaises(ValueError):
			validate_demo.run(company="C", start=date(2025, 1, 2), end=date(2025, 1, 1))
		with self.assertRaises(ValueError):
			validate_demo.run(company="C", start=date(2025, 1, 1), end=date(2025, 1, 1), reference={"site": 1})

	def test_integer_validation_rejects_split_fractional_units(self):
		common = dict(eligible=True, company="C", stock_uom="pcs", target_qty=2, must_be_whole_number=True)
		positions = {
			("I", "A"): dict(common, available_qty=3.8, shortage_qty=0),
			("I", "B"): dict(common, available_qty=.9, shortage_qty=1.1),
		}
		move = dict(company="C", item_code="I", stock_uom="pcs", source="A", target="B", qty=.5)
		order = dict(company="C", item_code="I", stock_uom="pcs", warehouse="B", qty=1.5)
		audit = validate_demo.Audit()
		validate_demo.check_plans(audit, dict(transfers=[move], procurement=[order]), positions)
		self.assertEqual(audit.failures["integer UOM"], 2)
