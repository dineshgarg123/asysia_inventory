"""The only Desk RPC. Never expose extraction helpers as remote methods."""

import frappe

from asysia_inventory.services.dashboard import load


@frappe.whitelist(methods=["POST"])
def dashboard(
	company: str,
	start: str,
	end: str,
	warehouse: str | None = None,
	item_group: str | None = None,
	item_code: str | None = None,
	exporting: int | str = 0,
	period: str = "daily",
) -> dict:
	headers = getattr(frappe.local, "response_headers", None)
	if headers is None:
		# v15 exposes the response object through after_request.
		frappe.local.asysia_private_response = True
	else:
		headers["Cache-Control"] = "private, no-store"
	if type(exporting) not in (int, str) or exporting not in (0, 1, "0", "1"):
		frappe.throw(frappe._("Invalid export option."))
	return load(frappe, company, start, end, warehouse, item_group, item_code, exporting=exporting in (1, "1"), period=period)


def protect_response(request, response):
	"""Apply only to dashboard requests on frameworks without local response headers."""
	if getattr(frappe.local, "asysia_private_response", False) is True and response is not None:
		response.headers["Cache-Control"] = "private, no-store"
