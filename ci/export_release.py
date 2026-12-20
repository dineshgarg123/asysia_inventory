"""Create a deterministic, scanned public source archive without repository history."""

import argparse
import gzip
import hashlib
import io
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ci"))
from audit import issues

TOP_LEVEL = {
	".editorconfig", ".eslintrc", ".gitignore", ".pre-commit-config.yaml", "README.md",
	"ANALYTICS.md", "CHANGELOG.md", "COMPATIBILITY.md", "CONTRIBUTING.md", "DASHBOARD.md", "RELEASE_NOTES.md", "SECURITY.md",
	"license.txt", "pyproject.toml",
}
EXCLUDED = {"AGENTS.md", "docs/release-review.md", "marketplace/policy-review.md"}
SOURCE_SUFFIXES = {".py", ".json", ".js", ".cjs", ".css", ".html", ".md", ".svg", ".yaml", ".yml", ".sh", ".toml", ".txt"}
ARCHIVE_MTIME = 315532800  # 1980-01-01; ZIP-based wheel builders reject earlier source mtimes.


def public_files():
	paths = [ROOT / name for name in TOP_LEVEL]
	for folder in (".github", "asysia_inventory", "ci", "docs", "marketplace"):
		paths.extend(path for path in (ROOT / folder).rglob("*") if path.is_file())
	selected = {}
	for path in paths:
		name = path.relative_to(ROOT).as_posix()
		if name in EXCLUDED or path.is_symlink():
			continue
		if name not in TOP_LEVEL and path.name != "Dockerfile" and path.suffix not in SOURCE_SUFFIXES:
			continue
		if any(part in {".git", "__pycache__", "node_modules"} for part in path.parts):
			continue
		if name.startswith(".github/") or name.startswith(("asysia_inventory/", "ci/", "docs/", "marketplace/")) or name in TOP_LEVEL:
			selected[name] = path
	return dict(sorted(selected.items()))


def create(output: Path):
	files = public_files()
	for name, path in files.items():
		for issue in issues(name, path.read_bytes()):
			raise SystemExit(f"Public export blocked: {issue} in {name}")
	if "license.txt" not in files or "README.md" not in files:
		raise SystemExit("Public export is missing required metadata")
	manifest = ("ASYSIA Advanced Inventory Analysis 1.0.0 public source\n"
		"Generated from reviewed working files. Original Git history is not included.\n\n" +
		"Files:\n" + "".join(f"{name}\n" for name in files)).encode()
	output.parent.mkdir(parents=True, exist_ok=True)
	with output.open("wb") as raw:
		with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as compressed:
			with tarfile.open(fileobj=compressed, mode="w") as archive:
				for name, path in files.items():
					data = path.read_bytes()
					info = tarfile.TarInfo(f"asysia_inventory-1.0.0/{name}")
					info.size = len(data)
					info.mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
					info.uid = info.gid = 0
					info.uname = info.gname = ""
					info.mtime = ARCHIVE_MTIME
					archive.addfile(info, io.BytesIO(data))
				info = tarfile.TarInfo("asysia_inventory-1.0.0/MANIFEST.txt")
				info.size, info.mode, info.mtime = len(manifest), 0o644, ARCHIVE_MTIME
				archive.addfile(info, io.BytesIO(manifest))
	digest = hashlib.sha256(output.read_bytes()).hexdigest()
	output.with_suffix(output.suffix + ".sha256").write_text(f"{digest}  {output.name}\n")
	print(f"{len(files)} source files; 0 hygiene findings; SHA256 {digest}; {output}")


if __name__ == "__main__":
	parser = argparse.ArgumentParser()
	parser.add_argument("--output", type=Path, required=True)
	create(parser.parse_args().output)
