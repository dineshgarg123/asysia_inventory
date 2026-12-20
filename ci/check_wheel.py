"""Check the exact wheel artifact before using it as release evidence."""

import argparse
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser()
parser.add_argument("wheel", nargs="?", type=Path)
args = parser.parse_args()
wheels = [args.wheel] if args.wheel else list(Path("dist").glob("asysia_inventory-*.whl"))
if len(wheels) != 1:
	raise SystemExit("Expected one freshly built ASYSIA wheel")
with ZipFile(wheels[0]) as wheel:
	names = set(wheel.namelist())
	required = {p.as_posix() for p in Path("asysia_inventory").rglob("*")
				if p.suffix in {".json", ".js", ".css", ".py", ".txt"} and p.is_file()}
	if missing := sorted(required - names):
		raise SystemExit(f"Missing wheel assets {missing}")
	if not any(n.endswith("/licenses/license.txt") for n in names):
		raise SystemExit("MIT notice missing from wheel")
	if any(n.startswith(("ci/", "marketplace/", ".git/")) or n.endswith("/provision.py") for n in names):
		raise SystemExit("Unexpected release content")
	print(f"Verified {len(required)} application files and the license")
