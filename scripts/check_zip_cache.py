"""Scan cached JM ZIP files and optionally delete corrupt archives."""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import yaml


DEFAULT_CONFIG = Path("config_bot_base.yaml")
ID_PATTERN = re.compile(r"\d{4,}")


def safe_print(text: str) -> None:
    """Print text safely on Windows consoles with non-UTF-8 code pages."""
    encoding = sys.stdout.encoding or "utf-8"
    print(text.encode(encoding, errors="replace").decode(encoding), flush=True)


@dataclass(frozen=True)
class BadZip:
    path: Path
    ids: list[str]
    error: str


def ids_from_name(path: Path) -> list[str]:
    """Extract JM-like numeric id segments from a cached filename."""
    return list(dict.fromkeys(part for part in path.stem.split("_") if ID_PATTERN.fullmatch(part)))


def load_books_folder(config_path: Path = DEFAULT_CONFIG) -> Path:
    """Load books_folder from config_bot_base.yaml."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    books_folder = data.get("books_folder")
    if not books_folder:
        raise ValueError(f"books_folder is not configured in {config_path}")
    return Path(str(books_folder))


def iter_zip_files(books_dir: Path) -> Iterable[Path]:
    """Yield top-level ZIP files in the books directory."""
    if not books_dir.exists():
        raise FileNotFoundError(f"Books directory not found: {books_dir}")
    return (p for p in books_dir.iterdir() if p.is_file() and p.suffix.lower() == ".zip")


def validate_zip(path: Path, full_crc: bool = False) -> str | None:
    """Return an error string when path is not a healthy ZIP, otherwise None."""
    try:
        with zipfile.ZipFile(path, "r") as zf:
            zf.infolist()
            bad_member = zf.testzip() if full_crc else None
        if bad_member is not None:
            return f"CRC check failed: {bad_member}"
        return None
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"


def scan_zip_cache(
    books_dir: Path,
    delete: bool = False,
    verbose: bool = False,
    full_crc: bool = False,
) -> list[BadZip]:
    """Scan books_dir and optionally delete corrupt ZIP caches."""
    bad_zips: list[BadZip] = []
    for index, path in enumerate(iter_zip_files(books_dir), start=1):
        if verbose:
            safe_print(f"checking #{index}: {path.name}")
        error = validate_zip(path, full_crc=full_crc)
        if error is None:
            continue
        bad_zips.append(BadZip(path=path, ids=ids_from_name(path), error=error))
        if delete:
            path.unlink(missing_ok=True)
    return bad_zips


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=None, help="Books directory to scan")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Config yaml path")
    parser.add_argument("--delete", action="store_true", help="Delete corrupt ZIP files")
    parser.add_argument("--verbose", action="store_true", help="Print each checked file")
    parser.add_argument("--full-crc", action="store_true", help="Read every member and verify CRC")
    args = parser.parse_args()

    books_dir = args.dir or load_books_folder(args.config)
    bad_zips = scan_zip_cache(
        books_dir,
        delete=args.delete,
        verbose=args.verbose,
        full_crc=args.full_crc,
    )

    if not bad_zips:
        safe_print(f"OK: no corrupt ZIP files found in {books_dir}")
        return 0

    action = "deleted" if args.delete else "found"
    safe_print(f"{action}: {len(bad_zips)} corrupt ZIP file(s) in {books_dir}")
    for item in bad_zips:
        ids = ",".join(item.ids) if item.ids else "unknown"
        safe_print(f"ids={ids}\tpath={item.path}\terror={item.error}")
    return 1 if not args.delete else 0


if __name__ == "__main__":
    raise SystemExit(main())
