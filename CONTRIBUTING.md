# Contributing

## Development setup

Use a disposable Bench with the supported Frappe and ERPNext major versions. Do not use production or shared customer records for tests. Python 3.11 or newer and Node.js are required for local regression checks. Bench provides Frappe and ERPNext dependencies. The analytics modules themselves add no runtime Python or JavaScript dependencies.

## Project rules

- Keep framework extraction in services and deterministic calculations in framework-independent analytics modules.
- Preserve authorization checks at every presentation boundary, including direct API calls and exports.
- Keep recommendations read-only. Do not add code that creates stock or purchase transactions.
- Use bound SQL parameters, preserve unknown evidence, and add tests for missing data, boundaries and permissions.
- Document changes to formulas, assumptions, thresholds and version behavior.
- Do not add customer data, credentials, site configuration, backups, logs or private exports.

## Checks

Run from the application root:

```bash
python3 -m pip install -r ci/test-requirements.txt
python3 -B -m unittest discover -v
python3 -B ci/test_release.py -v
node --check asysia_inventory/asysia_advanced_inventory_analysis/page/asysia_inventory/asysia_inventory.js
node asysia_inventory/tests/dashboard.test.cjs
python3 -B ci/audit.py
```

Use the pinned Ruff version from the CI workflow, run its configured checks, and build and inspect the wheel. The isolated v15/v16 acceptance workflow requires Docker and should use disposable resources. Report environment-dependent or skipped checks without presenting them as passing.
