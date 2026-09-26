"""Download and extract the Cricsheet IPL (men's) ball-by-ball dataset.

Source : https://cricsheet.org/downloads/ipl_male_json.zip
Placed : data/raw/ipl_male_json.zip  ->  data/raw/ipl_json/*.json

Cricsheet is the official, freely-redistributable provider of structured cricket
data. Nothing here is synthetic: if the download fails, the script stops with a
clear error rather than inventing data.

Usage
-----
    python scripts/download_data.py            # skip if already downloaded
    python scripts/download_data.py --force    # re-download and re-extract
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

# Allow "python scripts/download_data.py" from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("download")

_CHUNK_SIZE = 1024 * 256
_ZIP_MAGIC = b"PK"


def _download(url: str, destination: Path) -> Path:
    """Stream the dataset archive to ``destination``."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading dataset from %s", url)

    request = urllib.request.Request(
        url, headers={"User-Agent": "cricket-analytics-hub/1.0 (portfolio project)"}
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise RuntimeError(f"Unexpected HTTP status {status} for {url}")

            expected = int(response.headers.get("Content-Length") or 0)
            written = 0
            with open(destination, "wb") as handle:
                while True:
                    block = response.read(_CHUNK_SIZE)
                    if not block:
                        break
                    handle.write(block)
                    written += len(block)
                    if expected:
                        pct = written / expected * 100
                        print(f"\r  {written / 1_048_576:6.1f} MB / "
                              f"{expected / 1_048_576:.1f} MB ({pct:5.1f}%)", end="")
            print()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        destination.unlink(missing_ok=True)
        raise RuntimeError(
            f"Download failed: {error}. Check your connection, or download "
            f"{url} manually and save it to {destination}."
        ) from error

    if destination.read_bytes()[:2] != _ZIP_MAGIC:
        destination.unlink(missing_ok=True)
        raise RuntimeError(
            f"{destination.name} is not a valid ZIP archive. The URL may have "
            "changed; verify it at https://cricsheet.org/downloads/"
        )

    logger.info("Saved archive: %s (%.1f MB)", destination.name, destination.stat().st_size / 1_048_576)
    return destination


def _extract(archive_path: Path, target_dir: Path) -> int:
    """Extract the archive and return the number of JSON match files found."""
    target_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Extracting into %s", target_dir)

    try:
        with zipfile.ZipFile(archive_path) as archive:
            corrupt = archive.testzip()
            if corrupt is not None:
                raise RuntimeError(f"Corrupt member inside archive: {corrupt}")
            archive.extractall(target_dir)
    except zipfile.BadZipFile as error:
        raise RuntimeError(f"{archive_path.name} is not a readable ZIP archive.") from error

    json_files = sorted(target_dir.glob("*.json"))
    logger.info("Extracted %s match JSON files", f"{len(json_files):,}")
    return len(json_files)


def ensure_dataset(force: bool = False, url: str | None = None) -> Path:
    """Ensure the raw dataset exists on disk and return the JSON directory."""
    config.ensure_directories()
    url = url or config.CRICSHEET_IPL_URL

    existing = list(config.RAW_JSON_DIR.glob("*.json"))
    if existing and not force:
        logger.info(
            "Dataset already present (%s JSON files). Use --force to re-download.",
            f"{len(existing):,}",
        )
        return config.RAW_JSON_DIR

    if force or not config.RAW_ZIP_PATH.exists():
        _download(url, config.RAW_ZIP_PATH)

    count = _extract(config.RAW_ZIP_PATH, config.RAW_JSON_DIR)
    if count == 0:
        raise RuntimeError(
            f"No JSON files found in {config.RAW_JSON_DIR} after extraction. "
            "The archive layout may have changed."
        )
    return config.RAW_JSON_DIR


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="re-download and re-extract")
    parser.add_argument("--url", default=None, help="override the dataset URL")
    args = parser.parse_args()

    json_dir = ensure_dataset(force=args.force, url=args.url)
    total = len(list(json_dir.glob("*.json")))
    logger.info("Ready. %s match files in %s", f"{total:,}", json_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
