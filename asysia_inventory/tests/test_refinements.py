from datetime import date, timedelta
from unittest import TestCase

from asysia_inventory.analytics.engine import Policy, analyze
from asysia_inventory.analytics.recommendations import consolidate, explain
from asysia_inventory.analytics.xyz import period_variability, strategy

END = date(2026, 2, 1)


def position(warehouse, qty, **values):
	return dict(company="C", item_code="I", item_name="Bolt", warehouse=warehouse, stock_uom="pcs",
				actual_qty=qty, safety_stock=2, valuation_rate=5, must_be_whole_number=True, **values)


def plan(rows, prices=None):
	result = analyze(END, END, rows, [], [])
	bins = {(p["item_code"], p["warehouse"]): p for p in rows}
	for p in result["positions"]:
		p.update(item_name="Bolt", procurement_lead_days=p["lead_time_days"] or None, min_order_qty=5)
	explain(result, bins, [], END, prices or {})
	return result


class RecommendationTests(TestCase):
	def test_shared_source(self):
		r = plan([position("A", 9, reserved_qty=2), position("B", -2), position("C", 0)], {("I", "pcs"): 8})
		a, b = r["transfers"]
		self.assertEqual((a["protected_qty"], a["transferable"], a["remaining_surplus"]), (4, 5, 1))
		self.assertEqual((b["qty"], b["remaining_surplus"], b["remaining_shortage"]), (1, 0, 1))
		self.assertEqual((a["inventory_value"], a["avoidance_value"]), (20, 32))
		order, = r["procurement"]
		self.assertEqual((order["qty"], order["internal_qty"], order["estimated_cost"]), (1, 1, 8))
		self.assertIn("minimum", order["explanation"])
		self.assertEqual(a["required_by"], END)
		self.assertIsNone(order["order_by"])

	def test_multiple_sources_unknown_cost(self):
		rows = [position("A", 3), position("B", 4), position("C", -2, lead_time_days=4)]
		rows[1]["valuation_rate"] = None
		r = plan(rows)
		self.assertEqual([m["remaining_shortage"] for m in r["transfers"]], [2, 1])
		self.assertIsNone(r["transfers"][0]["inventory_value"])
		self.assertIsNone(r["transfers"][1]["avoidance_value"])
		p, = r["procurement"]
		self.assertEqual(p["internal_qty"] + p["qty"], 4)
		self.assertIsNone(p["estimated_cost"])
		self.assertEqual(p["order_by"], END - timedelta(days=4))

	def test_consolidation(self):
		lines = plan([position("A", 0), position("B", -1)], {("I", "pcs"): 4})["procurement"]
		other = [dict(lines[0], stock_uom="kg"), dict(lines[0], company="D")]
		result = consolidate(lines + other)
		self.assertEqual(len(result), 3)
		self.assertEqual(sum(r["qty"] for r in result), sum(r["qty"] for r in lines + other))
		self.assertEqual(result[1]["estimated_cost"], 20)
		self.assertIn("B (3)", result[1]["breakdown"])
		lines[1]["estimated_cost"] = None
		self.assertIsNone(consolidate(lines)[0]["estimated_cost"])

	def test_timing_and_whole_rounding(self):
		rows = [position("A", 4), position("B", 3, lead_time_days=5)]
		movement = dict(item_code="I", warehouse="B", actual_qty=-3, voucher_type="Delivery Note",
						posting_date=END, qty_after_transaction=3, stock_value=15, stock_value_difference=-15)
		supply = [dict(item_code="I", warehouse="B", schedule_date=END + timedelta(days=1), qty=1)]
		r = analyze(END - timedelta(days=1), END, rows, [], [movement], supply)
		for p in r["positions"]:
			p.update(item_name="Bolt", procurement_lead_days=5)
		explain(r, {("I", w["warehouse"]): w for w in rows}, supply, END, {})
		self.assertEqual(r["transfers"][0]["required_by"], END + timedelta(days=2))
		p, = r["procurement"]
		self.assertEqual((p["required_by"], p["residual_qty"], p["qty"]), (END + timedelta(days=3), 3.5, 4))


class DemandPeriodTests(TestCase):
	def test_calendar_periods(self):
		first = date(2025, 12, 31)
		rows = [dict(date=first + timedelta(days=i), consumption=int(i in (0, 32))) for i in range(33)]
		monthly = period_variability(rows, "monthly", Policy())
		self.assertEqual((monthly["period_count"], monthly["partial_periods"], monthly["adi"]), (3, 2, 1.5))
		self.assertEqual(monthly["positive_cv_squared"], 0)
		weekly = period_variability(rows, "weekly", Policy())
		self.assertEqual((weekly["period_count"], weekly["partial_periods"]), (5, 1))
		self.assertEqual(weekly["xyz"], "Z")
		self.assertIsNone(period_variability(rows[:1], "monthly", Policy())["xyz"])
		self.assertEqual(period_variability(rows[1:3], "weekly", Policy())["xyz"], "N")
		self.assertEqual(period_variability(rows[:1], "daily", Policy())["xyz"], "X")

	def test_default_and_strategies(self):
		args = (END, END, [position("A", 10), position("B", -2)], [], [])
		self.assertEqual(analyze(*args), analyze(*args, period="daily"))
		self.assertEqual(analyze(*args)["transfers"], analyze(*args, period="weekly")["transfers"])
		self.assertEqual(len({strategy(a, x) for a in "ABC" for x in "XYZ"}), 9)
		self.assertIsNone(strategy(None, "Z"))

	def test_daily_history_and_allocations_are_invariant_to_period(self):
		bins = [position("A", 500), position("B", 0), position("C", -10)]
		start = END - timedelta(days=180)
		events = [
			dict(item_code="I", warehouse="B", actual_qty=-3, voucher_type="Delivery Note",
				 posting_date=start + timedelta(days=i), qty_after_transaction=180 - i, stock_value=360 - i * 2,
				 stock_value_difference=-6)
			for i in range(0, 181, 3)
		]
		daily = analyze(start, END, bins, [], events)
		for period in ("weekly", "monthly"):
			r = analyze(start, END, bins, [], events, period=period)
			for k in ("transfers", "procurement"):
				self.assertEqual(r[k], daily[k])
			for p, base in zip(r["positions"], daily["positions"], strict=True):
				for k in ("history", "turnover", "annual_turnover", "stock_value", "excess_qty",
						  "excess_value", "risk", "shortage_qty", "abc_company", "abc_warehouse"):
					self.assertEqual(p[k], base[k])


class ProcurementRegressionTests(TestCase):
	def test_calculation_date_and_missing_moq(self):
		rows = [position("W", -1, lead_time_days=3)]
		result = plan(rows)
		p, = result["positions"]
		line, = result["procurement"]
		deadline = END - timedelta(days=3)
		self.assertEqual(line["order_status"], "Overdue")
		self.assertEqual(line["order_by"], deadline)
		for offset, status, minimum in ((-1, "Upcoming", None), (0, "Due today", 0), (10, "Overdue", -1)):
			p["min_order_qty"] = minimum
			explain(result, {}, [], END, {}, calculated_on=deadline + timedelta(days=offset))
			self.assertEqual(line["order_status"], status)
			self.assertEqual(result["consolidated"][0]["order_status"], status)
			self.assertEqual((line["required_by"], line["stockout_date"]), (END, END))
			self.assertIsNone(line["min_order_qty"])
			self.assertNotIn("minimum", line["explanation"])
			self.assertEqual(line["qty"], 3)
		self.assertIsNone(plan([position("W", 0)])["procurement"][0]["order_status"])

	def test_partial_coverage_and_conservation(self):
		from asysia_inventory.analytics.transfers import verify_plan

		result = plan([position("A", 4), position("B", -1.25), position("C", 0)])
		rows, moves, orders = (result[k] for k in ("positions", "transfers", "procurement"))
		a, b = sorted(orders, key=lambda x: x["warehouse"])
		self.assertEqual((a["internal_qty"], a["residual_qty"], a["qty"]), (2, 1.25, 2))
		self.assertEqual((b["internal_qty"], b["qty"]), (0, 2))
		self.assertEqual(result["consolidated"][0]["qty"], 4)
		for transfers, buys in ((moves * 2, orders), (moves, orders * 2), (moves, [a]),
								([], orders), (moves, [dict(a, qty=4), b])):
			with self.assertRaises(ValueError):
				verify_plan(rows, transfers, buys)
