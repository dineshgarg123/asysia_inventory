import frappe
from frappe.model.document import Document

from asysia_inventory.analytics.configuration import settings_policy


class ASYSIAInventorySettings(Document):
	def validate(self):
		user = frappe.session.user
		if not user or user == "Guest" or (user != "Administrator" and "System Manager" not in frappe.get_roles()):
			frappe.throw(frappe._("System Manager access is required."), frappe.PermissionError)
		try:
			settings_policy(self)
		except (TypeError, ValueError, OverflowError):
			frappe.throw(frappe._("Invalid inventory policy. Check the thresholds and warehouse rules."))
