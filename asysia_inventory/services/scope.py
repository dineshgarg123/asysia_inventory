"""Query-builder criteria for a server-authorized set of inventory positions."""

from pypika import Tuple
from pypika.terms import ValueWrapper


def position_criterion(item_field, warehouse_field, positions):
	"""Build a parameterized row scope from previously authorized inventory keys."""
	if positions is None:
		return None
	if not positions:
		return ValueWrapper(0) == ValueWrapper(1)
	return Tuple(item_field, warehouse_field).isin(sorted(positions))
