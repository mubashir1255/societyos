"""Create a source-only ZIP; exclude runtime data, credentials and dependencies."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument(
    "--output", type=Path, default=ROOT.parent / "SocietyOS_NextJS_Secured.zip"
)
args = parser.parse_args()
excluded_dirs = {
    ".git",
    ".venv",
    "node_modules",
    ".next",
    "__pycache__",
    "staticfiles",
    "private_media",
    "tls",
    "test-results",
    "playwright-report",
}
excluded_names = {"LOCAL_DEMO_CREDENTIALS.txt", "browser-results.json"}
files = []
for path in sorted(ROOT.rglob("*")):
    rel = path.relative_to(ROOT)
    if not path.is_file() or path.is_symlink():
        continue
    if any(part in excluded_dirs for part in rel.parts):
        continue
    if path.name in excluded_names:
        continue
    if path.name.startswith(".env") and not path.name.endswith(".example"):
        continue
    if (
        path.suffix in {".pyc", ".log", ".zip", ".tsbuildinfo"}
        or ".sqlite3" in path.name
    ):
        continue
    files.append(path)
args.output.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(args.output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
    for path in files:
        archive.write(path, Path("SocietyOS") / path.relative_to(ROOT))
print(
    f"Created {args.output.resolve()} ({len(files)} files, {args.output.stat().st_size:,} bytes)"
)
