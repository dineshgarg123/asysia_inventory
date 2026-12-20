from unittest import TestCase

from asysia_inventory.analytics.abc import classify, rankings


class ABCTests(TestCase):
	def test_boundaries(self):
		self.assertEqual(classify(dict(a=80, b=15, c=5, d=0, e=None, f=-1)),
						 dict(a="A", b="B", c="C", d="N", e=None, f=None))
		self.assertEqual(classify(dict(b=1, a=1), .5, .9), dict(a="A", b="B"))
		with self.assertRaises(ValueError):
			classify({}, .9, .8)

	def test_scope(self):
		c, w = rankings({("a", "1"): dict(gross_value=99), ("b", "2"): dict(gross_value=1)})
		self.assertEqual(c["b"], "C")
		self.assertEqual(w["2"]["b"], "A")
