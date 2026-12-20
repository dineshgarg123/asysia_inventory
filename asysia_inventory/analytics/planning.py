"""Position-level constraints for ERPNext stock planning."""

import re
from dataclasses import dataclass
from math import isclose

COMMITMENTS = {
	"Sales Order": "reserved_qty",
	"Work Order": "reserved_qty_for_production",
	"Production Plan": "reserved_qty_for_production_plan",
	"Subcontracting Order": "reserved_qty_for_sub_contract",
}


def protected(row):
	"""Cover each demand category once, then protect unmatched SRE categories."""
	hard = row.get("reservations_by_type") or {}
	by_type = sum(
		max(0, row.get(field) or 0, hard.get(kind, 0)) for kind, field in COMMITMENTS.items()
	)
	other = sum(max(0, qty) for kind, qty in hard.items() if kind not in COMMITMENTS)
	return max(by_type + other, row.get("reserved_stock") or 0)


def reservation_conflict(row):
	"""A stale Bin or an incomplete SRE extract cannot establish donor capacity."""
	if "reservations_by_type" not in row:
		return False
	return not isclose(
		sum(row["reservations_by_type"].values()), row.get("reserved_stock") or 0,
		rel_tol=0, abs_tol=1e-6,
	)


@dataclass(frozen=True)
class WarehouseRules:
	sources: frozenset[str] | None = None
	destinations: frozenset[str] | None = None
	restricted: frozenset[str] = frozenset()
	exclude_sources: frozenset[str] = frozenset()
	exclude_destinations: frozenset[str] = frozenset()

	def __post_init__(self):
		for name in ("sources", "destinations", "restricted", "exclude_sources", "exclude_destinations"):
			values = getattr(self, name)
			if values is None and name in ("sources", "destinations"):
				continue
			if isinstance(values, str) or values is None:
				raise ValueError("Expected a collection of warehouse IDs")
			object.__setattr__(self, name, frozenset(values))

	def permissions(self, row):
		w = row["warehouse"]
		flags = ("item_disabled", "warehouse_disabled", "is_rejected_warehouse", "is_wip", "is_restricted")
		description = " ".join(str(row.get(k) or "") for k in ("warehouse_type", "warehouse_name", "warehouse"))
		words = re.sub(r"[^a-z0-9]+", " ", description.lower())
		blocked = re.search(r"\b(wip|work (in )?(progress|process)|rejected|restricted)\b", words)
		if blocked or w in self.restricted or any(row.get(k) for k in flags):
			return False, False
		if not row.get("stock_uom") or row.get("must_be_whole_number", False) is None:
			return False, False
		return (
			w not in self.exclude_sources and (self.sources is None or w in self.sources),
			w not in self.exclude_destinations and (self.destinations is None or w in self.destinations),
		)
