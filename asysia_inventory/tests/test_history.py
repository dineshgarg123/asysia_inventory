from unittest import TestCase

from asysia_inventory.analytics.history import history, movement

START = "2025-01-01"
END = "2025-01-03"
SALE = dict(posting_date="2025-01-02", actual_qty=-3, voucher_type="Delivery Note",
			qty_after_transaction=7, stock_value=14, stock_value_difference=-6)


class HistoryTests(TestCase):
	def test_history(self):
		h = history(START, END, [dict(SALE, posting_date=END, actual_qty=1, stock_value_difference=2,
									 qty_after_transaction=8, stock_value=16), SALE],
					dict(qty_after_transaction=10, stock_value=20))
		self.assertEqual([d["qty"] for d in h["daily"]], [10, 7, 8])
		self.assertEqual(h["average_value"], 50 / 3)
		self.assertEqual((h["gross_qty"], h["net_qty"], h["net_value"]), (3, 2, 4))
		self.assertEqual(h["demand_days"], 1)

	def test_unknown(self):
		h = history(START, END, [dict(SALE, stock_value_difference=None)])
		for key in ("opening_qty", "average_qty", "average_value", "gross_value", "net_value"):
			self.assertIsNone(h[key])
		self.assertEqual(h["daily"][-1]["qty"], 7)
		with self.assertRaises(ValueError):
			history(END, START, [])

	def test_types(self):
		entry = dict(SALE, voucher_type="Stock Entry", stock_entry_purpose="Material Issue")
		self.assertEqual(movement(entry), "consumption")
		self.assertEqual(movement(dict(entry, is_opening="Yes")), "adjustment")
		self.assertEqual(movement(dict(entry, source_warehouse="A", target_warehouse="B")), "transfer")
		self.assertEqual(movement(dict(SALE, voucher_type="Purchase Receipt")), "return_out")
		self.assertEqual(movement(dict(SALE, voucher_type="Purchase Invoice", actual_qty=1)), "receipt")
		self.assertEqual(movement(dict(SALE, voucher_type="Stock Reconciliation")), "adjustment")

	def test_intraday_sequence_and_carry(self):
		rows = [dict(SALE, posting_time="10:00:00"), dict(SALE, posting_time="9:00:00",
													 qty_after_transaction=10)]
		h = history(START, END, rows)
		self.assertEqual(h["daily"][-1]["qty"], 7)
		with self.assertRaises(ValueError):
			history(START, END, [dict(SALE, actual_qty=None)])

	def test_reverse_earliest_only(self):
		later = dict(SALE, posting_time="13:00:00", qty_after_transaction=4, stock_value=8)
		h = history(START, END, [later, dict(SALE, posting_time="9:00:00")])
		self.assertEqual((h["opening_qty"], h["opening_value"], h["opening_source"]), (10, 20, "reconstructed"))
		self.assertEqual(h["daily"][0]["qty"], 10)
		h = history(START, END, [dict(SALE, actual_qty=7, stock_value_difference=14)])
		self.assertEqual((h["opening_qty"], h["opening_value"]), (0, 0))

	def test_unreliable_first_entry(self):
		for change in (dict(voucher_type="Stock Reconciliation"), dict(is_adjustment_entry=1),
					   dict(actual_qty=0), dict(stock_value=None), dict(actual_qty=7)):
			h = history(START, END, [dict(SALE, **change), dict(SALE, posting_date=END)])
			self.assertIsNone(h["opening_qty"])
			self.assertIsNone(h["opening_value"])
			self.assertIsNone(h["average_qty"])
