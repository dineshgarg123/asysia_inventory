from unittest import TestCase

from asysia_inventory.analytics.turnover import turnover

H = dict(daily=[{}]*10, average_value=50, net_value=100, daily_demand=2)


class TurnoverTests(TestCase):
	def test_ratios(self):
		self.assertEqual(turnover(H, 8, 360), dict(turnover=2, annual_turnover=72,
						 days_inventory=5, coverage_days=4, annual_demand=720))
		self.assertEqual(turnover(H, -1)["coverage_days"], 0)

	def test_missing(self):
		for avg in (None, -1, 0):
			self.assertIsNone(turnover(dict(H, average_value=avg), 1)["turnover"])
		self.assertIsNone(turnover(dict(H, net_value=-1), 1)["turnover"])
		t = turnover(dict(H, net_value=0, daily_demand=0), 5)
		self.assertEqual(t["turnover"], 0)
		self.assertIsNone(t["days_inventory"])
		self.assertIsNone(t["coverage_days"])
