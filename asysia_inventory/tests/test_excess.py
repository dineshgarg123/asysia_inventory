from datetime import date
from unittest import TestCase

from asysia_inventory.analytics.excess import excess

H = dict(last_demand=None, daily=[dict(date=date(2025, 4, 1))]*90, daily_demand=0)


class ExcessTests(TestCase):
	def test_idle(self):
		e = excess(H, 20, 2, safety=4)
		self.assertEqual((e["activity"], e["excess_value"]), ("nonmoving", 32))
		self.assertEqual(excess(dict(H, daily=[{}]), 1, None)["activity"], "insufficient history")
		self.assertIsNone(excess(H, 3, None)["excess_value"])
		self.assertEqual(excess(H, -2, 1)["excess_qty"], 0)

	def test_lead(self):
		h = dict(H, daily_demand=2, last_demand=date(2025, 3, 2))
		e = excess(h, 150, 2, lead=70)
		self.assertEqual((e["activity"], e["excess_qty"]), ("slow", 10))
		with self.assertRaises(ValueError):
			excess(h, 0, 0, slow_days=100)
