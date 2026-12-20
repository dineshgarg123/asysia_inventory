from unittest import TestCase

from asysia_inventory.analytics.xyz import variability


class XYZTests(TestCase):
	def test_calendar(self):
		self.assertEqual(variability([1, 1])["xyz"], "X")
		self.assertEqual(variability([0, 2])["xyz"], "Y")
		h = variability([0, 0, 3])
		self.assertAlmostEqual(h["cv"], 2**.5)
		self.assertTrue(h["intermittent"])
		self.assertEqual(h["xyz"], "Z")

	def test_limits(self):
		self.assertIsNone(variability([0])["cv"])
		self.assertEqual(variability([0])["xyz"], "N")
		for invalid in ([], [-1], [None]):
			with self.assertRaises(ValueError):
				variability(invalid)

	def test_positive_sizes(self):
		for values, label in (([0, 0], "no demand"), ([0, 2], "insufficient history"),
							  ([3, 3], "smooth"), ([1, 9], "erratic"),
							  ([3, 0, 3, 0], "intermittent"), ([1, 0, 9, 0], "lumpy")):
			self.assertEqual(variability(values)["demand_pattern"], label)
		h = variability([3, 0, 0, 3, 0, 0])
		self.assertEqual((h["adi"], h["positive_cv_squared"], h["xyz"]), (3, 0, "Z"))

	def test_pattern_thresholds(self):
		self.assertEqual(variability([3, 17])["demand_pattern"], "erratic")
		self.assertEqual(variability([3, 17], cv2_limit=.5)["demand_pattern"], "smooth")
		self.assertEqual(variability([1, 0, 1], adi_limit=1.5)["demand_pattern"], "intermittent")
		for limits in (dict(adi_limit=.9), dict(cv2_limit=-1)):
			with self.assertRaises(ValueError):
				variability([1], **limits)
