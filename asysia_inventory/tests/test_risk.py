from datetime import date, timedelta
from unittest import TestCase

from asysia_inventory.analytics.risk import stockout

TODAY = date(2025, 1, 1)


class RiskTests(TestCase):
	def test_timing(self):
		due = TODAY + timedelta(days=2)
		r = stockout(TODAY, 3, 2, 4, 1, [(due, 6), (TODAY, 2), (None, 3)])
		self.assertEqual((r["risk"], r["excluded_qty"]), ("low", 5))
		self.assertEqual(r["stockout_date"], TODAY + timedelta(days=5))
		late = stockout(TODAY, 3, 2, 4, 1, [(due + timedelta(days=1), 6)])
		self.assertEqual((late["risk"], late["shortage_qty"], late["stockout_date"]),
						 ("critical", 2, due))

	def test_edges(self):
		self.assertEqual(stockout(TODAY, -2, 0)["stockout_date"], TODAY)
		self.assertEqual(stockout(TODAY, 0, 0)["risk"], "no demand")
		self.assertEqual(stockout(TODAY, 5, 1, 3, 3)["risk"], "high")
		self.assertEqual(stockout(TODAY, None, 2)["risk"], "unknown")
		with self.assertRaises(ValueError):
			stockout(TODAY, 1, -1)
