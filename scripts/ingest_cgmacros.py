"""Bring CGMacros in: download, verify, harmonise, audit, build samples.

Usage: python scripts/ingest_cgmacros.py [--skip-download]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aegis.data.audit import build_audit  # noqa: E402
from aegis.data.cgmacros import (  # noqa: E402
    build_cgmacros_samples,
    extract_meals,
    ingest,
    save_samples,
    sensor_5min,
)
from aegis.data.download import (  # noqa: E402
    ARCHIVE_NAME,
    CHECKSUM_NAME,
    compute_sha256,
    download_cgmacros,
    parse_checksums,
)

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw/cgmacros")
    parser.add_argument("--processed", default="data/processed")
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args()

    raw = Path(args.raw)
    if not args.skip_download:
        download_cgmacros(raw)
    expected = parse_checksums(raw / CHECKSUM_NAME)[ARCHIVE_NAME]
    actual = compute_sha256(raw / ARCHIVE_NAME)
    if actual != expected:
        raise SystemExit(f"Archive checksum mismatch: expected {expected}, got {actual}")

    ingested = ingest(raw, args.processed)
    meals = extract_meals(ingested["frames"])
    sensor = sensor_5min(ingested["frames"])
    samples = build_cgmacros_samples(ingested["patients"], meals, sensor, threshold=0.8)
    save_samples(samples, Path(args.processed) / "samples_cgmacros.json")

    report = build_audit(ingested, meals, sensor, actual, len(samples))
    Path("reports/cgmacros_audit.md").write_text(report, encoding="utf-8")
    print(f"Audit written to reports/cgmacros_audit.md ({len(samples)} samples)")


if __name__ == "__main__":
    main()
