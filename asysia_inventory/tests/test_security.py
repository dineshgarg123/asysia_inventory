"""Structural release checks supplement the actual permission and query tests."""

import ast
from pathlib import Path
from unittest import TestCase

from pypika import MySQLQuery, Table

from asysia_inventory.services.scope import position_criterion


class SecurityTests(TestCase):
	def test_only_dashboard_can_be_called_remotely(self):
		root = Path(__file__).parents[1]
		methods = []
		for path in root.rglob("*.py"):
			tree = ast.parse(path.read_text())
			for node in ast.walk(tree):
				if isinstance(node, ast.FunctionDef):
					for decorator in node.decorator_list:
						if "whitelist" in ast.unparse(decorator):
							methods.append((str(path.relative_to(root)), node.name, ast.unparse(decorator)))
		self.assertEqual(methods, [("api.py", "dashboard", "frappe.whitelist(methods=['POST'])")])

	def test_query_builder_scope_is_bound_and_empty_scope_is_closed(self):
		bin_row = Table("tabBin")
		empty = position_criterion(bin_row.item_code, bin_row.warehouse, set())
		self.assertEqual(str(empty), "0=1")
		scope = position_criterion(bin_row.item_code, bin_row.warehouse,
								   {("quoted'item", "warehouse;name"), ("other", "W")})
		query = MySQLQuery.from_(bin_row).select(bin_row.item_code).where(scope)
		sql = query.get_sql()
		self.assertIn("quoted''item", sql)
		self.assertIn("warehouse;name", sql)
		self.assertIn("(`item_code`,`warehouse`) IN", sql)

	def test_no_recommendation_document_writes(self):
		root = Path(__file__).parents[1]
		for directory in ("services", "analytics"):
			for path in (root / directory).glob("*.py"):
				for node in ast.walk(ast.parse(path.read_text())):
					if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
						self.assertNotIn(node.func.attr, {"commit", "save", "submit", "db_set", "new_doc",
														 "set_value", "delete_doc", "insert"}, str(path))
