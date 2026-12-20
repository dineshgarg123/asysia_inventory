# Security and release verification

## Trust boundaries

The only ASYSIA RPC is the authenticated POST method `asysia_inventory.api.dashboard`. The user must have a listed stock or administration role, Page access and read permission for the inventory sources, including UOM. A URL, client-side filter or role alone grants no inventory access. Only the server determines the current user, company currency, settings, recipients and donor stock. SQL helpers, diagnostics and the user-switching live tests are trusted server code. Never whitelist them.

Permission-aware lists narrow the company, warehouses, groups, Items and Bin pairs. Document checks cover the selected masters even on broad requests, UOM, Stock Entry and purchasing parents. Bin, reservation and ledger list permissions are supplemented by individual checks for custom document hooks. Partial ledger visibility fails closed. Configure custom access restrictions consistently on both list and document APIs. Test unusual share, owner, permission-level and multi-company rules on the target site.

Inventory, openings, movements and inbound order SQL bind server-selected item/warehouse pairs. The movement query fetches at most the limit plus one row. Purchase line evidence must match authorized ledger positions, parent documents and readable pricing fields. The only interpolated identifiers or query fragments come from internal choices. WIP defaults and active Work Orders supply protection flags only. The API returns no raw Work Order, reservation, receipt or ledger documents. Denying receipt prices does not hide separately permitted stock valuation.

Drill-downs use the current authorized response. CSV requests recompute authorization, require Stock Ledger Entry export permission and discard stale results. A user with read access can still copy visible information. Revoking permissions cannot retrieve previous downloads. Refresh or exit Desk when switching access. Text fields are rendered as text nodes. Warehouse charts use generated labels. CSV fields are quoted and potential formula prefixes are guarded, including full-width variants. Import untrusted spreadsheets as text. Spreadsheet applications can reinterpret data on re-save. See [OWASP CSV Injection](https://owasp.org/www-community/attacks/CSV_Injection).

Only Administrator or a System Manager can validate settings changes. Stock users receive the effective analysis thresholds without the warehouse rule list. The recommendation engine does not create, update or submit documents. The settings form remains the intentional configuration write path.

## Read-only checks on the existing development site

Run inside the existing Frappe container after deploying the updated code. No schema patch is required for Phase 4B. Ensure the running workers have loaded the updated modules and hard-refresh Desk.

```bash
cd /workspace/development/frappe-work/frappe-bench
bench --site development.localhost execute asysia_inventory.services.compatibility.check_site
bench --site development.localhost execute asysia_inventory.tests.security_check.guest --kwargs '{"company":"ASYSIA Demo Manufacturing"}'
bench --site development.localhost execute asysia_inventory.tests.validate_demo.run
bench --site development.localhost execute asysia_inventory.tests.site_check.verify --kwargs '{"company":"ASYSIA Demo Manufacturing","days":181}'
bench --site development.localhost execute asysia_inventory.tests.site_check.procurement --kwargs '{"company":"ASYSIA Demo Manufacturing","start":"2026-06-01","end":"2026-11-28"}'
```

The Guest check verifies the framework whitelist gate and calls the dashboard directly as Guest with and without export. The Bench checks run in a dedicated Administrator process, switch only its in-memory identity and restore it in a finally block. They do not test HTTP transport, cookies, CSRF, browser caching or proxy behavior.

## Isolated security acceptance fixture

For the automated disposable v15/v16 test, use the [Docker acceptance instructions](docs/acceptance.md) after deployment approval. The repository-only provisioning script creates synthetic records inside its dedicated isolated site. The following manual alternative uses existing QA records and read-only checks.

Use an existing disposable test site only. Never prepare these records or change permissions on the demonstration or production site. The following is a fixture specification for an authorized test administrator. The diagnostic only reads existing records. No accounts, permissions, documents or settings are provisioned by this app.

1. Use two companies named ASYSIA QA and ASYSIA Other. Use ordinary non-group, eligible warehouses QA Visible - AQ and QA Hidden - AQ belonging to the first company. Use stock items QA-ITEM and QA-PRIVATE. On v16 use the QA company’s generated default Stores warehouse as the visible location, because the all-DocType Warehouse permission also filters the Company record. Supply actual warehouse names to the command, including that default in place of QA Visible - AQ.
2. Keep positive Bins for QA-PRIVATE at the visible warehouse and QA-ITEM at the hidden warehouse, with distinct sentinel balances. The latter should be a potential donor. Keep the second company's inventory distinct. Give the two scoped users access to precisely the visible warehouse and QA-ITEM in ASYSIA QA. Verify the hidden records are visible to the test administrator.
3. For QA-ITEM set a safety stock of 10 whole stock units. Start with no inventory at the visible warehouse. Use a submitted non-return Purchase Receipt in the test window for three packs at a company-currency base net rate of 20 per pack, conversion factor two, accepted into the visible warehouse. Confirm six stock units and no other price evidence, intervening issues, incoming purchase supply or adjustments. The visible receipt must be separate from hidden warehouse transactions.
4. Use a submitted Sales Order and its actual submitted Stock Reservation Entry for two of those units. Confirm Bin reserved stock is two, the matching sales commitment overlaps it and outstanding usage is zero. No delivery, transfer or consumption has occurred. The expected protected amount is two, available four, residual requirement six and estimated purchase cost 60. The fixture has no eligible visible donors.
5. Use three distinct enabled Desk user IDs. The outsider has no dashboard role. The reader and buyer have the required stock role, Page access, visible item group, UOM, ledger, Bin and reservation evidence. Only the buyer may read purchase prices and export Stock Ledger Entries. Neither can write ASYSIA Inventory Settings. Verify effective role grants, shares and user permissions rather than relying on role names. Use canonical User IDs on versions where they differ from email.
6. Start the window on the receipt posting date, within 366 days through the site's current day. Execute the following on the isolated site. The example uses a same-day receipt and the container's calendar date. Substitute the site's posting date if different.

```bash
START=$(date +%F)
bench --site security.localhost execute asysia_inventory.services.compatibility.check_site
bench --site security.localhost execute asysia_inventory.tests.security_check.isolated --kwargs "{\"company\":\"ASYSIA QA\",\"warehouse\":\"QA Visible - AQ\",\"item\":\"QA-ITEM\",\"other_company\":\"ASYSIA Other\",\"hidden_warehouse\":\"QA Hidden - AQ\",\"hidden_item\":\"QA-PRIVATE\",\"outsider\":\"outsider@example.test\",\"reader\":\"reader@example.test\",\"buyer\":\"buyer@example.test\",\"start\":\"$START\"}"
```

A successful run reports denied Guest access and PASS for isolation, pricing, reservations and settings. The check fails if evidence is missing or the control account cannot see the expected positive result. Investigate fixture setup before treating a failure as an application defect.

### Additional manual acceptance cases

- On separate isolated cases compare a receipt return, zero rate, canceled receipt and an invoice without stock update. None should supply a new cost. A qualifying stock-updating invoice can supply a price. Compare the latest permitted positive rate per stock unit.
- Compare a partially delivered reservation on v15 and an entry with transferred or consumed units on v16/v17 against the native ERPNext outstanding balance. An unresolved Bin discrepancy must block recommendations. Test hidden reservation evidence using an account with limited access.
- Use independent browser sessions for buyer, reader and outsider. Compare charts, drill-downs, transfer sources, purchase costs and authorized CSV rows. Check network responses for sensitive data, private no-store headers and absence of raw vouchers. Confirm no download after revocation and no inventory after sign-out. Verify the outsider and Guest cannot call the RPC. Confirm GET does not serve the POST-only RPC. Check denied settings access and System Manager access without saving.
- Verify unchanged transaction counts and balances before and after the checks on a quiet test site. Record actual framework versions, filter scope and anonymized results for each major.

## Release gates

The [Marketplace publishing guide](https://docs.frappe.io/cloud/marketplace/publishing-an-app-to-marketplace) requires public repository ownership, an acceptable license, unique name, current stable support and passing CI. The [authoring guidelines](https://docs.frappe.io/cloud/marketplace/app-authoring-guidelines) describe security scanning. Before submission complete copyright details, package all reviewed files, run tests and lint in CI, run Frappe Semgrep rules and dependency/secret scans, remediate findings and review the Marketplace audit report. Validate clean installs, upgrades and restricted sessions on actual target sites. Measure request latency with custom document hooks and large scopes. The SQL row cap does not bound every metadata or permission list query.

Use a private maintainer reporting channel for suspected issues. Establish and publish the verified reporting contact before release. Never post credentials, session tokens, customer records, exports or database backups to public issues.
