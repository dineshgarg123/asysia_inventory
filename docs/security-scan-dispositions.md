# Security scan dispositions

## Frappe Semgrep: `frappe-manual-commit`

**Disposition: documented test-fixture exception.** `ci/docker/provision.py` creates synthetic ERPNext documents in a freshly provisioned, isolated acceptance database. The script runs directly through the Python interpreter, disconnects, and is followed by separate Bench processes that migrate and verify those same records. The explicit commit is required to persist the test fixture across that disconnect. Removing it would roll back the fixture when the connection closes and make the later acceptance stages test an empty site.

The fixture is guarded by all of these conditions: `ASYSIA_ISOLATED=fresh-install`, site `asysia-qa.localhost`, database `asysia_ci` on the isolated Compose service `db`, Administrator session, the expected provisioner path under `/opt/qa`, and the Docker marker file. Provisioning also refuses a populated database except in explicit verification mode. This commit is not part of application runtime or recommendation handling and cannot target the existing development site through the runner.

The same-line `nosemgrep` marker records this narrow, reviewed exception. It does not cover any SQL, permission, API or application finding. No application SQL injection or authorization finding is suppressed.
