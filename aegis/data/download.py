"""Download and checksum verification for the CGMacros v1.0.0 PhysioNet dataset.

I fetch the published zip plus SHA256SUMS.txt, verify the archive against the
published checksum before extracting anything, and keep the raw data under
data/raw/ (gitignored). A verified download already on disk is reused.
"""

from __future__ import annotations

import hashlib
import logging
import urllib.request
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)

PHYSIONET_URL = "https://physionet.org/files/cgmacros/1.0.0/"
S3_URI = "s3://physionet-open/cgmacros/1.0.0/"
ARCHIVE_NAME = "CGMacros_dateshifted365.zip"
CHECKSUM_NAME = "SHA256SUMS.txt"


class ChecksumError(RuntimeError):
    """Raised when a downloaded file does not match its published checksum."""


def compute_sha256(file_path: Path | str) -> str:
    """Compute the SHA256 checksum of a file in chunks."""
    p = Path(file_path)
    sha256_hash = hashlib.sha256()
    with open(p, "rb") as f:
        for byte_block in iter(lambda: f.read(1024 * 1024), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def parse_checksums(checksum_file: Path | str) -> dict[str, str]:
    """Parse a SHA256SUMS.txt file into {filename: expected_hash}."""
    expected: dict[str, str] = {}
    for line in Path(checksum_file).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith("#"):
            expected[parts[1].lstrip("*")] = parts[0].lower()
    return expected


def verify_checksums(data_dir: Path | str, checksum_file: Path | str) -> bool:
    """Verify downloaded files against an official SHA256SUMS.txt file."""
    c_path = Path(checksum_file)
    if not c_path.exists():
        logger.warning("Checksum file not found: %s", c_path)
        return False
    base_dir = Path(data_dir)
    all_valid = True
    for filename, expected_hash in parse_checksums(c_path).items():
        target = base_dir / filename
        if not target.exists():
            logger.error("Missing file listed in checksums: %s", target)
            all_valid = False
        elif compute_sha256(target) != expected_hash:
            logger.error("Checksum mismatch for %s", filename)
            all_valid = False
    return all_valid


def _fetch(url: str, dest: Path) -> None:
    """Stream url to dest via a .part file so partial downloads never look done."""
    part = dest.with_suffix(dest.suffix + ".part")
    logger.info("Downloading %s -> %s", url, dest)
    with urllib.request.urlopen(url) as response, open(part, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1024 * 1024):
            out.write(chunk)
            done += len(chunk)
            if total and done % (64 * 1024 * 1024) < 1024 * 1024:
                pct = 100 * done / total
                logger.info("  %.0f%% (%.0f / %.0f MB)", pct, done / 1e6, total / 1e6)
    part.replace(dest)


def _extract_safely(archive: Path, dest: Path) -> None:
    """Extract a zip, refusing members that would escape dest."""
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise ValueError(f"Refusing zip member outside destination: {member.filename}")
        zf.extractall(dest)


def download_cgmacros(dest_dir: Path | str, base_url: str = PHYSIONET_URL) -> Path:
    """Download, verify, and extract CGMacros into dest_dir. Returns dest_dir.

    Idempotent: a checksum-verified archive already present is reused, and
    extraction is skipped if the data is already extracted.
    """
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / ARCHIVE_NAME
    checksums = dest / CHECKSUM_NAME

    _fetch(base_url + CHECKSUM_NAME, checksums)
    expected = parse_checksums(checksums).get(ARCHIVE_NAME)
    if expected is None:
        raise ChecksumError(f"{ARCHIVE_NAME} not listed in {CHECKSUM_NAME}")

    if archive.exists() and compute_sha256(archive) == expected:
        logger.info("Verified archive already present, reusing %s", archive)
    else:
        if archive.exists():
            logger.warning("Existing archive failed verification, re-downloading")
        _fetch(base_url + ARCHIVE_NAME, archive)
        actual = compute_sha256(archive)
        if actual != expected:
            archive.unlink(missing_ok=True)
            raise ChecksumError(
                f"Checksum mismatch for {ARCHIVE_NAME}: expected {expected}, got {actual}. "
                "Archive deleted, nothing extracted."
            )
        logger.info("Checksum verified: %s", expected)

    marker = dest / ".extracted"
    if marker.exists():
        logger.info("Already extracted in %s", dest)
    else:
        logger.info("Extracting %s", archive)
        _extract_safely(archive, dest)
        marker.write_text(expected + "\n", encoding="utf-8")
    return dest


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Download and verify CGMacros v1.0.0")
    parser.add_argument("dest", nargs="?", default="data/raw/cgmacros")
    args = parser.parse_args()
    download_cgmacros(args.dest)
    print(f"CGMacros ready in {args.dest}")
