"""Translate native Settings values into immutable analytics policy."""

from .engine import Policy
from .planning import WarehouseRules


def _checked(value):
	return value in (True, 1, "1")


def settings_policy(settings):
	blocked, sources, destinations = set(), set(), set()
	seen = set()
	for rule in settings.get("warehouse_rules") or []:
		name = rule.get("warehouse")
		if not name or name in seen:
			raise ValueError("Each warehouse must appear exactly once in the rules.")
		seen.add(name)
		if _checked(rule.get("restricted")):
			blocked.add(name)
		if _checked(rule.get("source_allowed")):
			sources.add(name)
		if _checked(rule.get("destination_allowed")):
			destinations.add(name)
	# With no allowlist, individual exceptions are applied at evaluation time.
	rules = WarehouseRules(
		sources=sources if _checked(settings.get("limit_sources")) else None,
		destinations=destinations if _checked(settings.get("limit_destinations")) else None,
		restricted=blocked,
		exclude_sources=seen - sources,
		exclude_destinations=seen - destinations,
	)
	return Policy(
		a=float(settings.get("abc_a")) / 100, b=float(settings.get("abc_b")) / 100,
		x=float(settings.get("xyz_x")), y=float(settings.get("xyz_y")),
		target_days=int(settings.get("target_days")), slow_days=int(settings.get("slow_days")),
		idle_days=int(settings.get("idle_days")), review_days=int(settings.get("review_days")),
		critical_days=int(settings.get("critical_days")), high_days=int(settings.get("high_days")),
		warehouses=rules,
	)
