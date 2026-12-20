# Release acceptance

## Local checks without deployment

Run in Bash from the app root. The two configuration checks require Compose v2 or newer and never call build, up or run.

```bash
set -euo pipefail
python3 -B -m unittest discover -v
python3 -B ci/test_release.py -v
node --check asysia_inventory/asysia_advanced_inventory_analysis/page/asysia_inventory/asysia_inventory.js
node asysia_inventory/tests/dashboard.test.cjs
python3 -B ci/audit.py
bash ci/acceptance.sh 15 --check
bash ci/acceptance.sh 16 --check
```

Before publication also run `python3 -B ci/audit.py --history`. This checks reachable Git blobs for selected patterns. Review commit authors, messages, tags, other refs, binary assets and ignored files separately. The scanner prints paths and categories without matched values. It cannot certify the absence of secrets. Use a dedicated full-history secret scanner before release. Never publish history with unresolved contact or credential findings.

## Docker acceptance after approval

Use a disposable Linux Docker host with Compose, Python 3, Bash, adequate free disk and memory, and access to Docker Hub, GitHub, Debian, PyPI and the JS package registry during build. Run one job at a time locally. The normal commands build images, start temporary containers and create **synthetic transactions**. They never use the development site's bench or database. Inspect the active Docker context first. Do not mount local sites or provide production credentials.

```bash
docker context show
bash ci/acceptance.sh 15
bash ci/acceptance.sh 16
```

The version matrix is pinned in [the runner](../ci/acceptance.sh). Each invocation generates a new Compose project name and random disposable credentials. The build reads the selected source from the current tree. The runtime network is internal, with no published ports or host mounts. MariaDB uses temporary storage. The EXIT trap removes the project's containers, volumes and local service images. Base images and builder cache may remain. If interrupted before cleanup, identify the exact random project using `docker compose ls -a`. Remove only the confirmed disposable project. Never run a global Docker prune.

The job installs ERPNext and ASYSIA on a new site, migrates, checks metadata and Guest denial, then exercises the [security fixture](../SECURITY.md). Fixture writes are confined to the special container runner outside the installed package. The runner requires the dedicated site, database, hostname, Administrator identity, opt-in and empty transactional tables. A second provisioning attempt on populated data is refused.

### Company permissions in the synthetic fixture

The restricted accounts have one permitted warehouse across all DocTypes. On v16, ERPNext populates Company.default_warehouse when creating Stores. Frappe checks this link when listing and reading Company. The fixture therefore uses that generated warehouse for visible inventory and keeps QA Hidden separate. v15 retains QA Visible. Before dashboard checks and after repeat migration, the runner verifies that both restricted accounts can list and read ASYSIA QA with USD currency and cannot list or read ASYSIA Other. A missing default or permission mismatch stops acceptance. Do not relax User Permissions to clear a failure.

### Expected results

- Two companies, separate private and visible inventory, three enabled user accounts and restricted User Permissions.
- Four separate submitted Purchase Receipts including a visible three-pack receipt at 20 per pack, with two stock units per pack.
- One submitted Sales Order and one submitted Stock Reservation Entry for the same two units.
- Six units on hand, two protected once, four available, six required, visible estimated cost 60 for the buyer. Reader pricing is unavailable and reader export is denied.
- Guest, outsider, cross-company, hidden warehouse and hidden item checks deny access. Neither scoped user can write settings.
- Live stock balances reconcile. Repeat migration and security checks pass without reprovisioning. A command error fails the job.

Repeating a migration tests idempotence. A separate upgrade from the previous complete release must still be tested when such an artifact exists. The internal Docker network has no web listener. Execute [browser acceptance](../DASHBOARD.md) on an authorized interactive QA site to cover sessions, chart rendering, CSV downloads, CSRF and sign-out.

## GitHub Actions

[CI](../.github/workflows/ci.yml) runs Python 3.11, 3.12 and 3.14 with Node 22 or 24, structural release tests, limited Ruff correctness rules, source hygiene and wheel contents. Successful regression jobs unlock both clean-install jobs. The workflow has read-only repository permissions and needs no repository secrets. It will run on pull requests, pushes to main and manual dispatch after the workflow is available in GitHub.

CI covers the current checkout. It does not replace history scanning, Frappe Semgrep review, dependency auditing or full pre-commit linting. Record the source revision, app version, actual dependency versions, platform, job link, diagnostic outputs and browser result in the release evidence. Revalidate upstream tags and dependencies before freezing the release.
