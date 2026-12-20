# Troubleshooting

Run commands inside the correct Bench container at its bench root. Set SITE to the exact site name. Start with read-only checks.

```bash
: "${SITE:?Set SITE}"
bench version
bench --site "$SITE" list-apps
env/bin/python --version
node --version
bench --site "$SITE" execute asysia_inventory.services.compatibility.check_site
```

| Symptom | What to check |
| --- | --- |
| Bench unavailable or Python symlink broken | Enter the existing Frappe container. The host may not have the container's runtime paths. |
| Package installation fails | Compare Python and Node versions with [the selected target](../COMPATIBILITY.md). Confirm the complete source and ERPNext dependency are present. |
| Missing field or table | Verify the matching framework pair, applied migrations and physical columns. Review customizations before attempting a migration on a backed-up test site. Never replace missing fields with zero. |
| Page missing or stale | Search Desk by title. Check site installation, Page roles, assets, worker reload and cache. Use the correct major-version route. |
| Permission denied | Check the logged-in user, Page, Company, warehouse, item group, item, Bin, UOM, ledger and underlying Stock Entries. Verify shares and custom hooks. Avoid broad role grants as a workaround. |
| Empty results | Check exact group selection, current Bin pairs, dates, company restrictions and ledger evidence on or before the cutoff. |
| Request too broad | Narrow the item, group, warehouse or date range. Limits are 366 days, 10,000 positions, 1,000,000 position-days and 250,000 movements. |
| Unknown opening | Inspect the prior noncancelled ledger or earliest valid movement. A reconciliation, adjustment or incomplete evidence can prevent reconstruction. |
| Few transfers or high purchases | Confirm all eligible donors are in scope. Review WIP, reservations, target coverage, incoming supply, conflicts, UOM and directional rules. |
| Missing purchase amount | Check submitted non-return stock purchases in the window, matching detail, warehouse, item, UOM, positive base net rate, conversion factor and field access. Stock Entries alone do not provide purchase prices. |
| Order marked overdue in history | Order status compares the original order date with the current site date. Check lead time and the original required date. |
| Export disabled or stale | Verify Stock Ledger Entry export permission. Refresh after permission or filter changes. Do not reuse stale responses. |
| Historical audit reports REVIEW | Inspect missing evidence, subsequent postings and each reference difference. A printed REVIEW can occur despite a successful shell exit. The reference dataset is specific to the demonstration site. |

For escalation provide sanitized release versions, relevant warning text and reproducible steps. Never include API keys, cookies, site configuration, backups, user lists, private warehouse names or unredacted exports. Follow the [security reporting procedure](../SECURITY.md).
