"""Export the CGMacros serving bundle the dashboard API loads.

Trains the same 3-seed Candidate S ensemble as the evaluation run
(train split only, validation early stopping, calibration quantiles) and
writes it to artifacts/bundle-cgmacros/ — gitignored, because trained
weights and per-participant reference profiles stay out of git. Run
scripts/ingest_cgmacros.py first if the samples file is missing.

Usage: python scripts/export_cgmacros_bundle.py
"""

from __future__ import annotations

import argparse
import logging

from aegis.training.export import export_cgmacros_bundle

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", default="data/processed/samples_cgmacros.json")
    parser.add_argument("--splits", default="configs/cgmacros_splits.json")
    parser.add_argument("--output", default="artifacts/bundle-cgmacros")
    args = parser.parse_args()
    export_cgmacros_bundle(
        samples_path=args.samples, splits_path=args.splits, output_dir=args.output
    )


if __name__ == "__main__":
    main()
