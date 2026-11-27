"""Package repository sources without local secrets, data or generated output."""

import fnmatch
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "artifacts",
    "dist",
    "build",
    "coverage",
    "playwright-report",
    "test-results",
    "__pycache__",
    ".cache",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".vscode",
    ".idea",
    "uploads",
    "media",
}
EXCLUDED_FILES = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "client_secret*.json",
    "credentials.json",
    "*.sqlite3",
    "*.sqlite3-*",
    "*.db",
    "*.db-*",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.tmp",
    "*.swp",
    ".DS_Store",
    "Thumbs.db",
)


def sources(directory):
    for path in sorted(directory.iterdir()):
        if path.is_symlink():
            raise ValueError(f"Review symlink before packaging: {path.relative_to(ROOT)}")
        if path.is_dir():
            if path.name not in EXCLUDED_DIRECTORIES and not path.name.endswith(".egg-info"):
                yield from sources(path)
        elif path.name == ".env.example" or not any(
            fnmatch.fnmatch(path.name, pattern) for pattern in EXCLUDED_FILES
        ):
            yield path


def main():
    output = ROOT / "artifacts/github/kapo-source.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    files = list(sources(ROOT))
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert ".env" not in archive.namelist()
        assert ".env.example" in archive.namelist()
    print(f"Source archive: {output} ({len(files)} files)")


if __name__ == "__main__":
    main()
