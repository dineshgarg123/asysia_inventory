# ASYSIA Advanced Inventory Analysis

The native Desk Page is **ASYSIA Advanced Inventory Analysis**. Its route is `asysia-inventory`. Search for the title in Desk or use [the development URL](http://development.localhost:8000/desk/asysia-inventory). Use the existing Desk origin if your port or protocol differs.

## Initial deployment with the Page and settings schema

Run inside the Frappe container with the updated application already mounted and installed. Use your normal backup procedure before changing the schema. Migration syncs the Page, Single settings DocType and child table and may run other pending site patches. The application adds no data patch.

```bash
cd /workspace/development/frappe-work/frappe-bench
bench --site development.localhost list-apps
bench --site development.localhost migrate
bench build --app asysia_inventory
bench --site development.localhost clear-cache
bench --site development.localhost execute asysia_inventory.tests.validate_demo.run
```

The standard Page loads its adjacent JS and CSS through Desk. There is no new npm dependency or separate frontend server. A development server with automatic reload should pick up the Python changes. If the running process has retained old Python modules, stop its existing foreground development process and run `bench start` from the bench directory. Avoid starting a second bench on the same ports. Hard reload Desk after deployment.

## Access and boundaries

See [Security and release verification](SECURITY.md) for role checks, isolated purchase receipt and reservation scenarios, and live validation commands.

- A signed-in user needs the Page and one of Stock User, Stock Manager or System Manager. They also need read access to Company, Warehouse, Item Group, Item, Bin, UOM and Stock Ledger Entry, including required quantity and valuation fields. Standard ERPNext roles differ in which of these permissions they grant. A role alone is insufficient. Stock Entry movements also require readable source Stock Entries.
- The only remote method is the POST endpoint `asysia_inventory.api.dashboard`. The client supplies company, start, end, optional warehouse, item_group, item_code, period and an export flag. It cannot supply role, identity, arbitrary SQL, policy or additional warehouse scope.
- The server uses permission-aware list queries and intersects allowed items, groups, company warehouses and Bin pairs. It checks explicit selections at document level, applies the selected company restriction on ERPNext v16 and v17 Items and verifies ledger IDs including prior snapshots before calling the engine. A partially visible ledger in the selected scope fails closed. Configure custom restrictions using Frappe User Permissions or permission query conditions so they also apply in list views.
- Live supply uses readable Purchase Orders. Hidden orders contribute nothing. Missing purchase permissions can therefore overstate a shortage. Live reservations use visible submitted entries and Bin commitments. Conflicting totals block recommendations. See [analytics assumptions](ANALYTICS.md).
- Every chart, table, KPI and allocation comes from the same authorized calculation. Returned rows omit raw vouchers, reservation documents, policy warehouse lists and daily observations. No shared analytics cache is used. Responses request private, no-store handling. Filter changes, errors and page exit discard results. Sorting, paging, chart selections and searches reuse the in-memory result.
- CSV requires Stock Ledger Entry export permission in addition to dashboard access. Export makes a fresh, permission-checked request and applies the current table selection, sort and search across all pages. Quantities remain numeric, currencies and UOMs are identified, and formula-like text is escaped. Changes since refresh may affect the download. As with other read access, an authorized viewer can copy displayed values.
- The dashboard does not post, reserve, transfer or order stock. Live availability can change while a recommendation is being reviewed.

## Settings

Open **ASYSIA Inventory Settings** from the Settings button as System Manager. The Single applies site-wide. Only System Managers and Administrator can save. Defaults preserve the engine's original calculations.

| Setting | Default | Meaning |
| --- | ---: | --- |
| ABC A / B | 80% / 95% | Cumulative share before the next ranked item |
| XYZ X / Y | 0.5 / 1 | Upper limits for daily demand CV |
| Slow / nonmoving | 30 / 90 days | Inactivity observed in the selected period |
| Target coverage | 60 days | Donor protection also covers lead time and the planning horizon |
| Planning horizon | 1 day | Minimum protection window for projected demand |
| Critical / high | 0 / 0 days | Optional alert windows. Critical always includes the planning horizon and lead time. High includes the safety stock gap. Extending an alert does not itself increase purchase quantities. |

Each warehouse can appear once. With the two list options off, unlisted locations remain eligible. Clear Source or Destination on a listed row to exclude that direction. Restricting destinations also suppresses purchase recommendations there. Enabling a list option excludes unlisted locations in that direction across the entire site. An empty enabled list allows none. Restricted overrides both directions. The engine's WIP, disabled and rejected protections always apply. Warehouse rules govern planning, while Frappe permissions govern data visibility.

## Reading the dashboard

The default window is 180 inclusive days through site today. Refresh after changing a filter. Item group matches the exact group. A single warehouse cannot see transfer donors outside the selection. Rankings and procurement suggestions therefore depend on scope.

- **Current planning** uses today's Bin snapshot, reservations and authorized scheduled supply. Today may be incomplete.
- **Historical simulation** uses the last available ledger close through the selected end date. Current item, UOM, warehouse and settings metadata are proxies. Historical reservations and incoming orders are excluded. Only accessible current Bin pairs with ledger evidence at the cutoff are included. Historical-only positions with deleted Bins are outside this dashboard.
- Inventory value and excess value are company-currency totals. Missing values produce a dash rather than a partial currency total. Excess quantities are grouped by stock UOM. Turnover is total net consumption cost divided by total average inventory value when defined. Coverage is the median of defined position coverage days. Risk, inactivity and movement counts are positions or recommendation lines, not unique items.
- ABC uses distinct items in the current selection. The matrix uses warehouse ABC and position XYZ. Warehouse value charts plot up to 12 locations and list all groups below. Click category buttons or matrix cells for details. The risk table focuses on critical and high positions. The full table includes the other risk levels.
- The query accepts at most 366 inclusive days through today, 10,000 visible positions, 1,000,000 position-days and 250,000 selected movements. Narrow the selection for larger datasets. The movement limit is checked after extraction. Batch permission checks and current company-level extraction can still cost time on large sites.

## Browser verification

1. Use an authorized session, select ASYSIA Demo Manufacturing, June 1 through November 28, 2026, leave other filters blank and refresh. Confirm Historical simulation, 1,175 positions, 200 items in ABC and inventory value 119,966,763.78. With default settings and unchanged full access, compare 104 transfer lines and 150 purchases against the previously validated run. Check the separate console validator for the nine ledger reference figures.
2. Select a chart category and a matrix cell. Confirm the table filter and counts. Use each tab, search, numeric sort and page controls. Verify CSV includes all matching rows and no other categories. Check Network for one dashboard request per refresh, no analytics requests during table interactions, and reauthorization on export.
3. Test an exact item group, item and single warehouse. Confirm transfer sources cannot escape the selection. End the period today and confirm the planning banner, timestamps, warnings, scheduled supply and reservation treatment. Check empty results, reversed dates and a future date.
4. Use existing restricted test accounts in separate browser sessions. Confirm denied companies and warehouses cannot be selected through a direct POST. Check hidden items and donors are absent from ABC, totals, details and exports. Confirm accounts without export permission cannot request exporting=1. Confirm Guest and unrelated roles cannot retrieve analysis and nonadministrators cannot save settings. Do not change production permissions for testing.
5. Check desktop, narrow tablet and mobile widths, keyboard navigation, scrollable tables, native chart rendering, dark mode and currency formatting. Review settings defaults without saving changes on the demo site. Test edits on an isolated test site.

## Local regression checks

```bash
cd /workspace/development/frappe-work/frappe-bench/apps/asysia_inventory
../../env/bin/python -m unittest discover -v
node asysia_inventory/tests/dashboard.test.cjs
```

The Python tests simulate Frappe permissions and exercise SQL on an in-memory SQLite fixture. Node tests use a small Desk and DOM harness. Neither replaces site migration, MariaDB checks, browser rendering or real user permission testing.

## Compatibility

See [Compatibility and installation](COMPATIBILITY.md) for version-specific paths, prerequisites, extraction rules and outstanding acceptance checks. The dashboard supports classic and newer chart APIs in the local harness. Verify chart selection in each real Desk version. This implementation uses MariaDB-style SQL and window functions.

## Phase 3 operator guide

### Update an existing development deployment

This revision changes Python, Page JS, CSS and documentation. It adds no DocTypes, fields or patches. After updating the mounted application source, use the existing Frappe container. The standard Page serves its files through Desk. No schema migration or new asset bundle is needed for these changes. Reload the development Python process if automatic reload is disabled, then hard-refresh the browser.

```bash
cd /workspace/development/frappe-work/frappe-bench
(cd apps/asysia_inventory && ../../env/bin/python -B -m unittest discover -v && node asysia_inventory/tests/dashboard.test.cjs)
bench --site development.localhost clear-cache
bench --site development.localhost execute asysia_inventory.tests.validate_demo.run
```

An older installation missing the Page or settings schema needs the full deployment procedure above. Use the [README](README.md) for a new installation.

### Reading indicators

See [demand periods and strategies](ANALYTICS.md#demand-periods-and-advisory-strategies) for bucket boundaries, partial history and the ADI and CV² rules.

The timestamp is in site time to the second. Currency uses the selected company's code and site currency precision when configured. Analytical estimates can be fractional even when actual recommendations are integral. The dashboard uses site float precision for stock quantities, preserves at least three decimal places of precision for estimates and exports underlying numeric values. A dash indicates missing or undefined evidence.

Aggregate period turnover divides total net consumption value by total average stock value. Annualized aggregate turnover scales this by 365 divided by the inclusive day count. Position median is the unweighted median of defined position turns. Median coverage uses defined coverage days only. Excess percentage divides excess value by total positive inventory value and is unavailable if an input is unknown or the denominator is nonpositive.

The risk card separates critical and high positions. Charts and badges use red for critical, nonmoving and Z, orange for high, slow and Y, green for low, active and X, gray for no demand and teal shades for ABC. Percentages use all authorized members of the plotted scope, including warehouses outside the top twelve. Warehouse labels in the chart correspond to the full names in the buttons below it.

### Reading recommendations

**Transfers** show original source capacity, reservations plus target stock protected, and destination shortage before rounding. Remaining balances reflect the allocation number even after sorting. The target's risk supplies the priority. Required by is the first projected stockout or safety shortfall within the horizon, taking account of earlier allocations and dated receipts. Immediate shortages use the cutoff date. A transfer is assumed immediately available. No transit time is invented.

**Purchases** show on-hand, protected reservations, scheduled supply, original analytical gap, internal coverage, residual gap and suggested units. The depletion date is the pre-action forecast. Required by accounts for earlier transfers. Order by subtracts the positive configured item lead time from required by, using calendar days and retaining overdue dates. A missing or zero lead time yields no order date. Order status compares order by with the site date at calculation time, including in historical simulations. Only earlier dates are overdue. An undated line has unknown status. Any overdue line makes its consolidated group overdue. A readable positive Item minimum is advisory and does not change quantity. Missing or nonpositive minimums remain unknown. No supplier minimum is inferred. **By item** sums already rounded purchase lines by company, item and stock UOM and lists each warehouse's share. Its order date is the earliest only when all lines are dated. It assumes no supplier, pack, price-break or alternate purchase UOM compatibility.

**Pricing evidence** is separate from inventory valuation. Redistribution estimates multiply suggested transfers by each source's positive cutoff valuation. Potential avoidance quantity is the total transfer quantity by stock UOM. Gross avoidance and residual purchase estimates use the latest visible positive net price from submitted non-return Purchase Receipt or stock-updating Purchase Invoice lines in the selected window and authorized item and warehouse scope. A positive inbound ledger movement must match the document, item, warehouse and stock UOM. When the detail ID is absent, only a unique matching line qualifies. Price evidence shows the document type and date or the reason no price qualified. The receipt's base net rate is divided by its positive conversion factor. The resulting company-currency stock-unit rate can be used across visible warehouses for the same item. Receipt access and readable child fields are required. No Bin rate, selling rate or unrestricted global purchase rate replaces missing evidence. A missing component makes the corresponding monetary total unavailable. Estimates exclude logistics, taxes outside net price and negotiation. Do not book them as savings.

### Controls and access

Use **Columns** for per-tab visibility, **Full screen** for an expanded table, Escape to return, and **Reset drill-down** to clear the category and search. Choose 10, 25, 50 or 100 rows. Sticky columns reduce on small displays. Preferences last for this Desk page instance. CSV exports the current visible columns and all matching rows from a fresh permission check. Search uses visible columns. The item code opens the authorized Item form.

The API additionally accepts `period` with values `daily`, `weekly` or `monthly`. The selection is included on export. A Stock User without receipt cost permissions can still inspect eligible replenishment lines with unavailable procurement estimates. Historical simulation uses current master policies and excludes live commitments. Unavailable receipt evidence, exclusions and partial periods are reported above the cards.

### Phase 3 acceptance

- With daily selected, compare all nine references using the console validator. Separately compare the June 1 through November 28, 2026 browser snapshot under full access and unchanged defaults. Expected inventory is USD 119,966,763.78, excess USD 87,370,140.40, 104 transfers and 150 residual purchase lines. Compare the 1,160,158 prior checks and approximately 3.4 seconds as a previous observation, not a performance guarantee.
- Switch to weekly and monthly. Verify partial periods and a single-period selection, matrix counts and strategies, then confirm unchanged inventory and allocation quantities. Compare **By item** totals with purchases per item and UOM. Trace a donor across several requests and a destination across several sources.
- Check dark and light themes at widths of 360, 768 and 1440 pixels. Confirm no page-level horizontal scrollbar, sticky headers, key columns, item links, tooltips, visible column export and full-screen exit.
- Repeat the restricted-user checks above, including a user without receipt price access. Check a stale refresh or export cannot repopulate cleared results. The console validator checks the underlying engine. It does not exercise Desk user permissions, price visibility or visual presentation.
