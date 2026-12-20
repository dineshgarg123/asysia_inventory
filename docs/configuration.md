# Configure inventory analysis

Settings are site-wide. A change affects every company using this site on the next refresh. Record existing values before changing them and compare the same scope before and after each change.

## Grant access

1. Give the analyst a Desk account and Stock User, Stock Manager or System Manager role. Confirm Page access. A role alone is insufficient.
2. Review effective read permissions for Company, Warehouse, Item Group, Item, Bin, UOM and Stock Ledger Entry. Include the quantity, valuation and movement fields used by the dashboard. Stock Entry movements also require the underlying stock documents.
3. Apply Company, Warehouse and Item User Permissions as required. Check the broad company view as well as an explicit warehouse selection.
4. Grant Stock Reservation Entry and Purchase Order evidence only when appropriate. Incomplete evidence can restrict recommendations or overstate shortages. Purchase Receipt or stock-updating Purchase Invoice access and readable net rates are required for cost estimates.
5. Grant Stock Ledger Entry export only to users allowed to download results. Keep settings changes with Administrator and System Managers. Verify with a separate user session.

## Set policy

Open **ASYSIA Inventory Settings** in Desk. The values below come from the shipped Single DocType.

| Control | Default | How to choose |
| --- | --- | --- |
| ABC A / B | 80% / 95% | Set increasing cumulative consumption-value cutoffs. The rank uses cumulative value before adding the next item. |
| XYZ X / Y | 0.5 / 1 | Set increasing, nonnegative coefficient-of-variation limits. Use consistent bucket sizes when comparing runs. |
| Slow / nonmoving | 30 / 90 days | Set the second threshold above the first. Select enough history to observe inactivity. |
| Target coverage | 60 days | Donors retain demand for at least the longest of coverage, lead time and planning horizon, plus safety stock. |
| Planning horizon | 1 day | Use a positive review interval. Lead time can extend the horizon. |
| Critical / high alerts | 0 / 0 days | Optional additional alert windows. High must be at least critical. Changing these windows alone does not increase orders. |

## Restrict transfer routes

Source and destination lists operate independently. With lists disabled, unlisted warehouses remain eligible. Add a row and clear a direction to exclude it. Enable an allowlist only after entering the complete set of permitted warehouses across all companies. An empty enabled list allows none.

A restricted row overrides both directions. WIP, disabled, rejected and protected locations remain excluded. Blocking a destination also suppresses its purchase suggestions. These settings control planning, while Frappe permissions control visibility.

For example, to keep a regional store available for replenishment but prevent it donating, add it once, clear **Source** and keep **Destination** enabled. Verify the store in the purchase view and confirm it never appears as a donor.

## Validate a change

Run an all-warehouse view first. Compare with a single-warehouse view, which excludes external donors. Inspect the remaining source and destination quantities in allocation sequence. Whole units round donor availability down and requirements up. Fractional analytical gaps can remain visible. Missing or nonpositive item minimums do not increase recommendations.

Daily demand includes zero-demand days. Weekly and monthly periods include partial buckets without scaling. Short windows can leave variability unknown. Review [the calculation reference](../ANALYTICS.md) before changing thresholds to influence a distribution.

After an upgrade confirm saved settings, child rows and access restrictions survived migration. Use the [troubleshooting guide](troubleshooting.md) for warnings.
