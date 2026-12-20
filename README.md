# ASYSIA Advanced Inventory Analysis

**Read-only inventory analysis and replenishment planning in ERPNext Desk.**

Find stock that can move between warehouses, see what still needs purchasing and check how each recommendation was calculated. ASYSIA uses ERPNext stock history and the current user's authorized inventory scope. It creates no purchase orders, stock transfers or reservations.

[Installation and upgrades](COMPATIBILITY.md) · [Configuration](docs/configuration.md) · [Dashboard](DASHBOARD.md) · [Formulas](ANALYTICS.md) · [Troubleshooting](docs/troubleshooting.md) · [Security](SECURITY.md)

## Release status

**1.0.0 · Release candidate prepared, not published.** ERPNext v15 and v16 clean installation and isolated acceptance have passed, including restricted-user checks, receipt and reservation scenarios, transfer conservation and repeat migration. ERPNext v17 remains experimental and is not included in the stable compatibility claim. See [version evidence](COMPATIBILITY.md#acceptance-evidence).

| Target | Current evidence |
| --- | --- |
| ERPNext v15 | Acceptance passed on Frappe 15.131.0 / ERPNext 15.129.0; see evidence and limits in [compatibility](COMPATIBILITY.md) |
| ERPNext v16 | Acceptance passed on Frappe 16.66.0 / ERPNext 16.63.0; see evidence and limits in [compatibility](COMPATIBILITY.md) |
| ERPNext v17 | Experimental. Diagnostics passed on the existing development site; no isolated clean-install support claim |

## What you can do

- Compare inventory value, turnover, demand, coverage, excess and stockout risk by company, warehouse, item group and item.
- Explore ABC consumption value, XYZ variability and intermittent demand. Switch between daily, weekly and monthly demand buckets.
- Review available donor stock after commitments and protected demand. Follow each transfer allocation through to the remaining warehouse requirement.
- Consolidate purchases by item and compatible stock unit. Check due dates, overdue orders, advisory minimums and cost evidence.
- Search, sort, filter and export authorized rows. CSV export rechecks permissions.

## Install on a test site

Use an existing Bench with matching Frappe and ERPNext majors and MariaDB. Python 3.11 is the application floor. The selected framework may require a newer runtime. No extra analytics libraries, API credentials or separate frontend service are required.

Follow the [installation guide](COMPATIBILITY.md) for runtime versions, backup, clean installation, upgrades and rollback. The public source repository is [github.com/dineshgarg123/asysia_inventory](https://github.com/dineshgarg123/asysia_inventory). After the v1.0.0 release tag is published, install it with the following commands:

```bash
bench get-app --branch v1.0.0 https://github.com/dineshgarg123/asysia_inventory
bench --site "$SITE" install-app asysia_inventory
```

After installation, run the read-only schema check from the bench root.

```bash
bench --site "$SITE" execute asysia_inventory.services.compatibility.check_site
```

Search Desk for **ASYSIA Advanced Inventory Analysis**. Stock User, Stock Manager or System Manager access is required along with Page and underlying data permissions. System Managers can open **ASYSIA Inventory Settings**.

## First analysis

1. Select the company and keep Warehouse blank to include all permitted transfer sources.
2. End today to include current reservations and authorized supplier orders. End in the past to simulate a historical ledger close using current master settings.
3. Refresh, read the warnings and select a chart category to inspect its rows.
4. Review the transfer table before purchases. Compare the original shortage, internal coverage, residual gap and suggested quantity in stock units.
5. Check receipt evidence before relying on estimates. An unavailable amount is unknown. Estimated purchase avoidance is potential displaced purchasing and must not be booked as savings.

## Validation and contributions

Run from the application root with Python 3.11+ and a recent Node.js.

```bash
python3 -m pip install -r ci/test-requirements.txt
python3 -B -m unittest discover -v
python3 -B ci/test_release.py -v
node asysia_inventory/tests/dashboard.test.cjs
python3 -B ci/audit.py
```

See [isolated acceptance](docs/acceptance.md) for the Docker matrix, real ERPNext documents and restricted-user tests. Read [contribution guidance](CONTRIBUTING.md) before contributing. Keep site files, credentials, customer exports and private records out of issues and patches.

[Changelog](CHANGELOG.md) · [Privacy policy draft](docs/privacy-policy-draft.md) · [Terms draft](docs/terms-of-service-draft.md) · [ASYSIA](https://asysiallc.com) · [MIT license](license.txt)
