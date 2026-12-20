"""Small public-tree hygiene check. Print categories and paths, never matched values."""

import argparse
import re
import subprocess
from pathlib import Path

PATTERNS = {
	"private key": rb"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----",
	"credential": rb"(?:gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{40,}|AKIA[A-Z\d]{16})",
	"literal secret": rb"""(?i)(?:api_secret|access_token|db_password|password)["']?\s*[:=]\s*["'][^"'\s$]{6,}["']""",
	"embedded authentication": rb"(?i)\b(?:https?|mysql|redis|postgres)://[^\s/:]+:[^\s/@]+@",
	"contact review": rb"(?i)\b[\w.%+-]+@(?!(?:[\w.-]+\.)?(?:test|invalid|example)\b)[\w.-]+\.[a-z]{2,}\b",
}
UNSAFE = re.compile(r"(?i)(^|/)(\.aws|\.codex|\.agents|\.env(?:\..*)?|__pycache__|node_modules|"
					r"(?:common_)?site_config\.json)(/|$)|\.(csv|sql|pem|key|sqlite3?|xlsx|log|bak|pyc|gz|zip)$")
PUBLIC_CONTACT = b"contact@asysiallc.com"


def issues(name, content):
	if UNSAFE.search(name):
		yield "private or generated path"
	for label, pattern in PATTERNS.items():
		matches = re.findall(pattern, content)
		if matches and not (label == "contact review" and
			content.count(PUBLIC_CONTACT) == len(matches)):
			yield label


def git(*args):
	return subprocess.check_output(["git", *args])


def files(history=False):
	if history:
		for line in git("rev-list", "--objects", "--all").decode().splitlines():
			oid, _, name = line.partition(" ")
			if name and git("cat-file", "-t", oid).strip() == b"blob":
				yield f"{oid[:10]} {name}", git("cat-file", "blob", oid)
	else:
		for name in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0"):
			if name:
				path = Path(name)
				if path.is_symlink():
					raise SystemExit(f"Review symbolic link {name}")
				yield name, path.read_bytes()


if __name__ == "__main__":
	parser = argparse.ArgumentParser()
	parser.add_argument("--history", action="store_true")
	args = parser.parse_args()
	count = findings = 0
	for name, content in files(args.history):
		count += 1
		for label in issues(name, content):
			print(f"{label}  {name}")
			findings += 1
	print(f"{count} files checked, {findings} findings")
	raise SystemExit(int(bool(findings)))
