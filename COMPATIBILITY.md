# ASYSIA installation and compatibility

## Evidence and scope

ERPNext v15 and v16 acceptance passed in isolated Docker environments. The evidence below records the exact pinned pairs reported by the maintainer. The common extraction fields were also compared with these ERPNext tags and the local v17 source. Local tests exercise SQLite fixtures and a simulated Desk API. MariaDB with window functions is the intended database. The v17 development environment is experimental and has not received an isolated clean-install acceptance claim.

| Frappe / ERPNext source pair | Candidate bench runtime | WIP default | Reservation usage deducted | Desk path |
|---|---|---|---|---|
| [15.131.0](https://github.com/frappe/frappe/tree/v15.131.0) / [15.129.0](https://github.com/frappe/erpnext/tree/v15.129.0) | Python 3.11 or 3.12, Node 22 | Manufacturing Settings | Delivered | `/app/asysia-inventory` |
| [16.66.0](https://github.com/frappe/frappe/tree/v16.66.0) / [16.63.0](https://github.com/frappe/erpnext/tree/v16.63.0) | Python 3.14, Node 24 | Company | Delivered, transferred, consumed | `/desk/asysia-inventory` |
| 17.0.0-dev / 17.0.0-dev | Existing development bench, Python 3.14 and branch-compatible Node | Company | Delivered, transferred, consumed | `/desk/asysia-inventory` |

The package floor is Python 3.11. The selected Frappe and ERPNext releases can impose stricter requirements. Bench ranges identify candidate majors. Earlier point releases and customized schemas may lack required fields. Only matching majors are accepted. Use separate benches for the three rows. Never switch an existing site's ERPNext major as part of this app upgrade.

All versions retain active Work Order WIP protection, restricted warehouses, warehouse rules, company scope and whole-unit constraints. A blank supported WIP setting means no default is configured. A missing WIP source stops extraction. Only v15 uses the delivered-only model. Unexpected additional reservation usage fields on v15 require review. Missing modern fields cannot select the legacy calculation. Permission-limited reservation evidence generates a warning and discrepancies with Bin block recommendations. Only readable positive purchase prices qualify.

## Prerequisites

Use [Frappe installation requirements](https://docs.frappe.io/framework/user/en/installation) for the selected branch. The disposable acceptance jobs use MariaDB 10.11 with v15, MariaDB 11.8 with v16, Redis and Yarn Classic. No additional apt packages are required by the app itself. Ensure workers, web processes and Bench use the same Python environment. Have a tested restoration procedure and sufficient space for database and file backups.

For an automated, disposable install without a public repository, use the [Docker acceptance runner](docs/acceptance.md). The following procedure assumes a provisioned, compatible bench. Get the app once per bench and install it separately on each authorized site.

## Clean installation on each target

Start inside the corresponding existing Frappe container at its bench root. Use an isolated site with the matching ERPNext major already installed. Check the version pair, runtime and site before proceeding. The examples require Bash. Set SITE to the actual site, APP_REPOSITORY to a complete reviewed source repository and APP_REF to its reviewed release branch or tag. Before publication the working tree includes untracked application files. A checkout of the initial commit alone is incomplete. Do not fetch it over the mounted development app.

```bash
: "${SITE:?Set SITE}" "${APP_REPOSITORY:?Set APP_REPOSITORY}" "${APP_REF:?Set APP_REF}"
bench version
env/bin/python --version
node --version
bench --site "$SITE" list-apps
bench --site "$SITE" backup --with-files
bench get-app --branch "$APP_REF" "$APP_REPOSITORY"
bench --site "$SITE" install-app asysia_inventory
bench --site "$SITE" migrate
bench build --app asysia_inventory
bench --site "$SITE" clear-cache
bench --site "$SITE" list-apps
bench --site "$SITE" execute asysia_inventory.services.compatibility.check_site
```

If the complete app is already present on this bench, omit get-app. On an empty site, verify the Page and default settings before expecting inventory. Do not load demo data as an installation step.

## Same-major upgrade on each target

Back up the site and preserve the original app revision or mounted files. Review other pending site patches because migrate runs site-wide. Run the first block before replacing any code.

```bash
: "${SITE:?Set SITE}"
bench version
bench --site "$SITE" list-apps
bench --site "$SITE" backup --with-files
```

Deploy the reviewed app revision through the existing deployment process. On the existing development mount, the edited sources are already in place. If the Python package registration needs refreshing, use the bench environment with an isolated Flit build backend. Do not replace framework packages.

```bash
bench pip install --no-deps -e ./apps/asysia_inventory
bench --site "$SITE" migrate
bench build --app asysia_inventory
bench --site "$SITE" clear-cache
bench --site "$SITE" execute asysia_inventory.services.compatibility.check_site
```

Ensure the normal application processes have reloaded the new Python modules and hooks. Hard-refresh Desk. If any step fails, stop and investigate the reported schema, version or permission mismatch. Restore the matching prior app and site backup through the bench operator's recovery process if rollback is needed.

## Rollback

Keep the previous app artifact, full backup including files, site encryption key and exact framework versions together in private storage. If migration fails, preserve the error, stop the rollout and restore the matching code and database on an isolated recovery bench first. Verify attachments, settings, inventory and permissions before returning the site to service. Removing the app can remove its settings. Do not use uninstall as a rollback.

## Read-only checks after either procedure

The diagnostic checks common DocType metadata and physical columns, branch-specific WIP and reservation fields, the Desk Page record and settings policy. It does not certify balances, role enforcement or browser rendering. On a populated site with actual ledger activity, set COMPANY to a valid company and run the live Bin and donor check.

```bash
: "${COMPANY:?Set COMPANY}"
bench --site "$SITE" execute asysia_inventory.tests.site_check.verify --kwargs "$(env/bin/python -c 'import json,sys; print(json.dumps(dict(company=sys.argv[1], days=181)))' "$COMPANY")"
```

For the existing ASYSIA demo only, run the following from the development container.

```bash
cd /workspace/development/frappe-work/frappe-bench
bench --site development.localhost execute asysia_inventory.services.compatibility.check_site
bench --site development.localhost execute asysia_inventory.tests.validate_demo.run
bench --site development.localhost execute asysia_inventory.tests.site_check.verify --kwargs '{"company":"ASYSIA Demo Manufacturing","days":181}'
bench --site development.localhost execute asysia_inventory.tests.site_check.procurement --kwargs '{"company":"ASYSIA Demo Manufacturing","start":"2026-06-01","end":"2026-11-28"}'
```

Compare all nine historical references and inspect REVIEW warnings. The rolling current check uses today's balances. It can report missing closing evidence if the window or dataset lacks ledger history. Procurement totals depend on filters, permissions, calculation date and policy. Never force them to match a different snapshot.

## Version-specific acceptance

- **v15** — confirm the global Manufacturing Settings default is protected, including an active Work Order at another warehouse. Compare submitted reservations with reserved less delivered. Confirm classic chart selection, private response headers and form-encoded CSV permission checks.
- **v16** — test distinct company WIP defaults, company-restricted items, all three usage fields and Desk navigation. Confirm denied exports and restricted warehouse filters across two companies.
- **v17 development** — repeat v16 checks, compare the historical validator with Phase 3, and verify native bar and donut selection and authorized CSV downloads.
- **Every target** — verify existing settings survive upgrade. Compare one historical and one live window, confirm insufficient evidence blocks affected recommendations, test a restricted user and follow [the browser checklist](DASHBOARD.md). Capture the exact app versions and results before claiming installation support.

## Acceptance evidence

Maintainer-reported isolated Docker acceptance passed for Frappe 15.131.0 / ERPNext 15.129.0 and Frappe 16.66.0 / ERPNext 16.63.0. The v16 buyer permission issue was corrected and the v15 acceptance suite was rerun afterward. The reported scenarios covered clean install, migration, asset build, compatibility diagnostics, restricted-user and cross-company checks, actual purchase receipt pricing, reservations, transfer conservation and repeat migration. The dashboard was manually checked. These are acceptance results for the pinned fixtures and scenarios, not a guarantee for customized sites or every point release.

Final post-remediation isolated acceptance was subsequently rerun on both pinned pairs after the Query Builder security changes and passed, as reported by the maintainer. The tested source includes the security-remediation tree prepared for v1.0.0. No application source changes have been made since that reported acceptance; the current release-preparation edits are documentation and packaging only.

The v17 site's previous Phase 4A and 4B diagnostics passed. It remains experimental because isolated clean-install acceptance is absent. No v17 stability claim is made.
