"""Standard-library checks for the release harness. No database or daemon required."""

import ast
import os
import re
import runpy
import tarfile
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = runpy.run_path(str(ROOT / "ci/docker/provision.py"))
GUARD = FIXTURE["guard"]
ISSUES = runpy.run_path(str(ROOT / "ci/audit.py"))["issues"]


class ReleaseTests(unittest.TestCase):
	def setUp(self):
		self.site = SimpleNamespace(
			local=SimpleNamespace(site="asysia-qa.localhost"),
			conf=SimpleNamespace(db_name="asysia_ci", db_host="db"),
			session=SimpleNamespace(user="Administrator"), db=Mock(), __version__="16.63.0",
		)
		self.site.db.count.return_value = 0

	def test_fixture_refuses_missing_opt_in(self):
		with patch.dict(os.environ, {"ASYSIA_ISOLATED": ""}), self.assertRaises(RuntimeError):
			GUARD(self.site, False)
		self.site.db.count.assert_not_called()

	@patch.dict(os.environ, {"ASYSIA_ISOLATED": "fresh-install"})
	def test_fixture_refuses_unrelated_targets(self):
		for owner, field, value in (
			(self.site.local, "site", "existing-site.localhost"), (self.site.conf, "db_host", "localhost"),
			(self.site.conf, "db_name", "another"), (self.site.session, "user", "Guest"),
			(self.site, "__version__", "17.0.0-dev"),
		):
			with patch.object(owner, field, value), self.assertRaises(RuntimeError):
				GUARD(self.site, False)
		self.site.db.count.assert_not_called()

	@patch.dict(os.environ, {"ASYSIA_ISOLATED": "fresh-install"})
	def test_fixture_refuses_repeat_provisioning(self):
		for version in ("15.131.0", "16.66.0"):
			self.site.__version__ = version
			GUARD(self.site, False)
		self.site.db.count.return_value = 1
		with self.assertRaises(RuntimeError):
			GUARD(self.site, False)
		GUARD(self.site, True)

	def test_v16_warehouse_link_restricts_company(self):
		company = FIXTURE["COMPANY"]
		stores = "Stores - AQ"
		allowed = {"QA Visible - AQ"}
		fw = Mock(__version__="16.66.0")

		def query(dt, filters, fields):
			if dt == "Warehouse":
				self.assertEqual(filters, dict(name=stores, company=company, is_group=0,
											   disabled=0, is_rejected_warehouse=0))
				return [dict(name=stores, company=company)]
			self.assertEqual(dt, "Company")
			if filters["name"] != company:
				return []
			if fw.session.user != "Administrator" and stores not in allowed:
				return []
			row = dict(name=company, default_currency="USD", default_warehouse=stores)
			return [{field: row[field] for field in fields}]

		fw.get_list.side_effect = query
		fw.has_permission.side_effect = lambda dt, action, doc: doc == company and stores in allowed
		fw.session.user = "buyer"
		with self.assertRaisesRegex(RuntimeError, "got 0"):
			FIXTURE["check_company_access"](fw, "buyer")
		fw.session.user = "Administrator"
		visible = FIXTURE["visible_warehouse"](fw, create=True)
		self.assertEqual(visible, stores)
		self.assertEqual(FIXTURE["visible_warehouse"](fw), visible)
		allowed = {visible}
		for user in ("buyer", "reader"):
			fw.session.user = user
			FIXTURE["check_company_access"](fw, user)
		fw.get_all.assert_not_called()

	def test_v16_missing_or_foreign_default_fails_closed(self):
		for rows in ([[]], [[dict(name=FIXTURE["COMPANY"])]],
					 [[dict(name=FIXTURE["COMPANY"], default_warehouse="X")],
					  [dict(name="X", company=FIXTURE["OTHER"])]]):
			fw = Mock(__version__="16.66.0")
			fw.get_list.side_effect = rows
			with self.assertRaises(RuntimeError):
				FIXTURE["visible_warehouse"](fw, create=True)

	def test_v15_keeps_separate_visible_warehouse(self):
		fw = Mock(__version__="15.131.0")
		fw.get_list.return_value = [dict(name="QA Visible - AQ", company=FIXTURE["COMPANY"])]
		self.assertEqual(FIXTURE["visible_warehouse"](fw), "QA Visible - AQ")
		fw.get_list.assert_called_once_with("Warehouse",
			filters=dict(company=FIXTURE["COMPANY"], warehouse_name="QA Visible"), fields=["name", "company"])

	def test_restricted_company_preflight_fails_closed(self):
		valid = dict(name=FIXTURE["COMPANY"], default_currency="USD")
		for first, second, grant in (([dict(valid, name="Other")], [], True),
									([dict(name=FIXTURE["COMPANY"])], [], True),
									([valid], [], False), ([valid], [dict(name="Other")], True)):
			fw = Mock()
			fw.get_list.side_effect = [first, second]
			fw.has_permission.return_value = grant
			with self.assertRaises(RuntimeError):
				FIXTURE["check_company_access"](fw, "reader")

	def test_noninteractive_database_bootstrap(self):
		runner = (ROOT / "ci/acceptance.sh").read_text()
		entry = (ROOT / "ci/docker/entry.sh").read_text()
		self.assertIn("run --rm -T --no-deps acceptance </dev/null", runner)
		self.assertIn('--db-root-username root --db-root-password "${QA_ROOT:?}"', entry)
		self.assertIn(" cron ", (ROOT / "ci/docker/Dockerfile").read_text())

	def test_release_metadata(self):
		project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
		hooks = runpy.run_path(str(ROOT / "asysia_inventory/hooks.py"))
		self.assertEqual(project["license"], hooks["app_license"])
		self.assertEqual(hooks["app_publisher"], "ASYSIA")
		self.assertEqual(hooks["app_email"], "contact@asysiallc.com")
		self.assertNotIn("email", project["authors"][0])
		notice = (ROOT / "license.txt").read_text()
		self.assertIn(project["authors"][0]["name"], notice)
		self.assertNotIn("[year]", notice)
		version = runpy.run_path(str(ROOT / "asysia_inventory/__init__.py"))["__version__"]
		self.assertIn(version, (ROOT / "CHANGELOG.md").read_text())

	def test_review_categories(self):
		self.assertTrue(list(ISSUES("site_config.json", b"{}")))
		self.assertTrue(list(ISSUES("private.csv", b"")))
		self.assertTrue(list(ISSUES("source", b"admin" + b"@" + b"mail.local")))
		self.assertTrue(list(ISSUES("source", b"password" + b"=" + b"'sample-value'")))
		self.assertFalse(list(ISSUES("source", b"buyer@example.test")))
		self.assertFalse(list(ISSUES("source", b"contact@asysiallc.com")))
		self.assertTrue(list(ISSUES("source", b"person" + b"@" + b"asysiallc.com")))

	def test_pypika_test_dependency_uses_python_314_wheel(self):
		requirements = (ROOT / "ci/test-requirements.txt").read_text().splitlines()
		self.assertIn("PyPika==0.51.1", requirements)

	def test_public_archive_uses_wheel_compatible_timestamps(self):
		exporter = runpy.run_path(str(ROOT / "ci/export_release.py"))
		with tempfile.TemporaryDirectory() as temp_dir:
			output = Path(temp_dir) / "release.tar.gz"
			exporter["create"](output)
			with tarfile.open(output, "r:gz") as archive:
				self.assertTrue(all(member.mtime >= 315532800 for member in archive.getmembers()))

	def test_ci_isolation(self):
		compose = (ROOT / "ci/docker/compose.yaml").read_text()
		self.assertIn("internal: true", compose)
		self.assertNotRegex(compose, r"(?m)^\s*(ports|volumes|privileged|network_mode|container_name):")
		workflow = (ROOT / ".github/workflows/ci.yml").read_text()
		self.assertNotIn("pull_request_target", workflow)
		self.assertIn("contents: read", workflow)
		self.assertIn("major: [15, 16]", workflow)
		for action in re.findall(r"uses: (\S+)", workflow):
			self.assertRegex(action, r"@[a-f0-9]{40}$")
		for path in (ROOT / "ci").rglob("*.py"):
			ast.parse(path.read_text(), feature_version=(3, 11))

	def test_ci_runs_security_scans(self):
		workflow = (ROOT / ".github/workflows/ci.yml").read_text()
		for command in ("semgrep scan --metrics=off", '"$RUNNER_TEMP/gitleaks" dir --redact .',
						"python -m pip_audit .", "python -m pip_audit -r ci/test-requirements.txt"):
			self.assertIn(command, workflow)
		self.assertIn("docs/security-scan-dispositions.md", (ROOT / "ci/docker/provision.py").read_text())


if __name__ == "__main__":
	unittest.main()
