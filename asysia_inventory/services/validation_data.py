"""Independent, read-only evidence for the demo integration check."""


def ledger(company):
	import frappe

	# Keep the entire demo ledger so missing opening rows, post-window changes
	# and extraction omissions are distinguishable. Use database time ordering.
	return frappe.db.sql(
		"""
		SELECT s.name, s.item_code, s.warehouse, s.posting_date, s.voucher_type,
			s.voucher_no, s.actual_qty, s.qty_after_transaction, s.stock_value,
			s.stock_value_difference, s.valuation_rate, s.is_adjustment_entry,
			s.stock_uom, e.purpose, e.is_opening, e.is_return,
			d.s_warehouse, d.t_warehouse
		FROM `tabStock Ledger Entry` s
		LEFT JOIN `tabStock Entry` e ON s.voucher_type = 'Stock Entry' AND e.name = s.voucher_no
		LEFT JOIN `tabStock Entry Detail` d ON d.parent = e.name AND d.name = s.voucher_detail_no
		WHERE s.company = %(company)s AND COALESCE(s.is_cancelled, 0) = 0
		ORDER BY s.posting_date, s.posting_time, s.creation, s.name
		""",
		{"company": company},
		as_dict=True,
	)
