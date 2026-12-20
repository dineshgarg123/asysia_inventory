"""Pure orchestration for a single company and current snapshot."""

from collections import defaultdict
from dataclasses import dataclass, field, fields
from math import isfinite

from .abc import rankings
from .excess import excess
from .history import day, history
from .planning import WarehouseRules, protected, reservation_conflict
from .risk import stockout
from .transfers import allocate
from .turnover import turnover
from .xyz import period_variability


@dataclass(frozen=True)
class Policy:
	a: float = 0.8
	b: float = 0.95
	x: float = 0.5
	y: float = 1.0
	intermittent_below: float = 0.5
	target_days: int = 60
	slow_days: int = 30
	idle_days: int = 90
	review_days: int = 1
	year_days: int = 365
	adi_limit: float = 1.32
	cv2_limit: float = 0.49
	warehouses: WarehouseRules = field(default_factory=WarehouseRules)
	critical_days: int = 0
	high_days: int = 0

	def __post_init__(self):
		if not all(isfinite(getattr(self, f.name)) for f in fields(self) if f.name != "warehouses"):
			raise ValueError("Policy values must be finite")
		if not (0 < self.a < self.b <= 1 and 0 <= self.x < self.y and 0 <= self.intermittent_below <= 1):
			raise ValueError("Invalid classification thresholds")
		if not 0 < self.slow_days < self.idle_days or self.target_days < 0:
			raise ValueError("Invalid inventory thresholds")
		if self.adi_limit < 1 or self.cv2_limit < 0:
			raise ValueError("Invalid demand pattern limits")
		if not 0 <= self.critical_days <= self.high_days:
			raise ValueError("High risk days must be at least critical risk days, both nonnegative.")
		if self.review_days < 1 or self.year_days <= 0:
			raise ValueError("Invalid planning periods")


def _key(row):
	return row["item_code"], row["warehouse"]


def histories(start, end, balances, movements, positions=()):
	start, end = day(start), day(end)
	if start > end:
		raise ValueError("Invalid history range")
	openings = {_key(row): row for row in balances}
	events = defaultdict(list)
	for row in movements:
		events[_key(row)].append(row)
	keys = set(openings) | set(events) | {_key(p) for p in positions}
	return {k: history(start, end, events[k], openings.get(k)) for k in sorted(keys)}


def analyze(start, as_of, bins, balances, movements, incoming=(), policy=None, *, period="daily"):
	policy = policy or Policy()
	bins = list(bins)
	movements = list(movements)
	companies = {p["company"] for p in bins}
	companies.update(row["company"] for row in movements if row.get("company"))
	if len(companies) > 1:
		raise ValueError("Analyze one company at a time")
	hist = histories(start, as_of, balances, movements, bins)
	company, warehouses = rankings(hist, a=policy.a, b=policy.b)
	orders = defaultdict(list)
	for row in incoming:
		due = row.get("schedule_date")
		orders[_key(row)].append((day(due) if due else None, row["qty"]))
	results = []
	for p in sorted(bins, key=_key):
		item, warehouse = key = _key(p)
		h = hist[key]
		safety = max(0, p.get("safety_stock") or 0)
		lead = max(0, p.get("lead_time_days") or 0)
		actual = p.get("actual_qty")
		reserved = protected(p)
		available = None if actual is None else actual - reserved
		source, destination = policy.warehouses.permissions(p)
		conflict = reservation_conflict(p)
		if conflict:
			source = destination = False
		results.append(dict(
			company=p["company"], item_code=item, warehouse=warehouse, stock_uom=p["stock_uom"],
			stock_value=p.get("stock_value"), eligible=source or destination, actual_qty=actual,
			can_donate=source, can_receive=destination, reservation_conflict=conflict,
			must_be_whole_number=bool(p.get("must_be_whole_number")),
			available_qty=available, protected_reservations=reserved,
			safety_stock=safety, lead_time_days=lead, abc_company=company[item],
			abc_warehouse=warehouses[warehouse][item], history=h,
			**period_variability(h["daily"], period, policy),
			**turnover(h, actual, policy.year_days),
			**excess(h, available, p.get("valuation_rate"), safety, lead,
					 max(policy.target_days, policy.review_days), policy.slow_days, policy.idle_days),
			**stockout(day(as_of), available, h["daily_demand"], lead, safety, orders[key],
					   policy.review_days, policy.critical_days, policy.high_days),
		))
	return dict(positions=results, **allocate(results))
