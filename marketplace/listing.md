# ASYSIA Advanced Inventory Analysis

**Internal submission draft for v1.0.0. Publication requires final gates and owner approval.**

| Listing field | Proposed value |
| --- | --- |
| Publisher | ASYSIA |
| Author | Dinesh Kumar Garg |
| Application ID | `asysia_inventory` |
| License | MIT |
| Candidate | 1.0.0, prepared and unpublished |
| Website | [ASYSIA](https://asysiallc.com) |
| Support | contact@asysiallc.com (owner-verified forwarding and delivery) |
| Privacy and terms | Drafts in `docs/`; legal/operator review and verified public URLs pending |
| Category proposal | Inventory management |
| Logo | [Proposed 512 × 512 icon](icon.svg), pending approval and final format check |

## Summary

Find surplus stock and plan warehouse transfers before buying.

## Long description

Inventory teams can compare stock levels with historical demand across their authorized ERPNext warehouses. Select a company and period, then use the charts and tables to investigate slow-moving items, excess stock and projected shortages.

Explore consumption value with ABC and demand variability with XYZ. Compare daily, weekly and monthly patterns, inspect a warehouse's remaining stock after each proposed transfer and review residual purchasing needs by item. The dashboard separates current planning from historical simulations.

Recommendations account for reservations, protected stock, warehouse eligibility and whole-unit rules. Purchase estimates use eligible receipt prices when available. Missing evidence is identified for review. Users can inspect the calculations and export authorized rows. The app creates no stock or purchasing transactions.

## Listing assets to capture

Use synthetic data and a dedicated browser profile. Crop the browser chrome and hide account identifiers, site addresses and vendor names. Capture working UI after stable acceptance. Keep screenshots separate from the long description.

| Screen | Caption |
| --- | --- |
| Company overview | Inspect inventory value, coverage and stockout risk in one view. |
| ABC–XYZ matrix | Select a demand segment and review its items. |
| Transfer recommendations | Check protected donor stock and remaining need after allocation. |
| Purchases | Compare internal coverage with residual quantities and receipt evidence. |
| Warehouse settings | Control the locations eligible to send and receive inventory. |
| Mobile detail view | Search and review item-level recommendations on a smaller screen. |

For a short demo, start with a shortage, inspect available surplus, then open the purchase breakdown. End with the buyer and restricted reader views to show price visibility and export permissions.

## Submission checklist

- Approve policy drafts and brand assets and confirm the application ID is available.
- Supply approved public Website, Support, Documentation, Terms of Service and Privacy Policy links. Only the proposed website is currently supplied. Do not submit a placeholder address.
- Provide the reviewed public GitHub repository and successful CI evidence for the current stable major. Check [release acceptance](../docs/acceptance.md) before advertising additional versions.
- Complete security review, including Frappe Semgrep, secret and dependency scans. Confirm no private contact details or confidential records in any published revision.
- Verify the final logo at thumbnail size in a circular crop. Export the approved asset in the format accepted by the submission form. Attach approved screenshots and release notes.
- After approval, complete publisher registration and draft listing, submit the reviewed version, inspect audit findings, remediate them and request review.

See the [publishing guide](https://docs.frappe.io/cloud/marketplace/publishing-an-app-to-marketplace) and [app authoring guidelines](https://docs.frappe.io/cloud/marketplace/app-authoring-guidelines).
