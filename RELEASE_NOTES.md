# ASYSIA Advanced Inventory Analysis v1.0.0

**Release status: prepared, not published.**

ASYSIA Advanced Inventory Analysis adds a native Frappe Desk workspace for inventory history and read-only planning recommendations.

## Highlights

- Analyze historical inventory, consumption, receipts, transfers, returns, adjustments, demand variability, ABC and XYZ classifications, turnover, coverage, excess stock and stockout risk.
- Review transfer-before-buy allocations, protected donor stock, residual purchase requirements, receipt-backed price estimates and overdue order dates.
- Configure classification, inactivity, planning, stockout and warehouse eligibility thresholds through native Frappe settings.
- Filter and drill down by authorized company, warehouse, item group and item; export permission-checked results as CSV.
- Keep recommendations read-only. The application does not create Stock Entries, Purchase Orders or other inventory transactions.

## Compatibility

Final isolated acceptance passed for ERPNext v15.129.0 with Frappe 15.131.0 and ERPNext v16.63.0 with Frappe 16.66.0 after the Query Builder security remediation, as reported by the maintainer. ERPNext v17 remains experimental and is not included in the stable compatibility claim. See [COMPATIBILITY.md](COMPATIBILITY.md) for version details and limitations.

## Security and data handling

Dashboard data, drill-downs and exports enforce server-side permissions. Internal extraction functions are not public API endpoints. The application uses no external runtime dependencies and does not transmit inventory data to external analytics services. See [SECURITY.md](SECURITY.md) and [DASHBOARD.md](DASHBOARD.md).

## Installation

Install on a compatible ERPNext v15 or v16 bench using the instructions in [COMPATIBILITY.md](COMPATIBILITY.md). Back up the target site before upgrades and validate the app against the site’s exact ERPNext/Frappe versions and customizations.

## Known limitations

- ERPNext v17 is experimental.
- Customized schemas and permissions may require separate validation.
- Privacy and terms drafts require operator and legal review before public submission.
- The release is prepared for review and has not been published or submitted to the Frappe Marketplace.

Copyright (c) 2026 Dinesh Kumar Garg. Licensed under MIT.
