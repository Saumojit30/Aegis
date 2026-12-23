"""Run the Aegis backend API for the dashboard demo.

The dashboard itself is the Next.js app in services/frontend/ (npm run dev,
http://localhost:3000); this runner starts the API it calls. If the CGMacros
serving bundle has been exported it is used; otherwise the committed
synthetic-demo bundle serves and /health says so. Nothing here falls back
to mock predictions silently: /health reports the active provider.
"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import uvicorn

from services.backend.db import init_db, seed_database_if_empty

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aegis.demo")


def main() -> None:
    parser = argparse.ArgumentParser(description="Aegis backend API for the dashboard demo")
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        default=int(os.environ.get("AEGIS_PORT", os.environ.get("PORT", "8000"))),
        help="Port to bind the API server to (default: 8000 or AEGIS_PORT)",
    )
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Host address to bind to")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Accepted for compatibility; the API runner opens no browser",
    )
    args, _ = parser.parse_known_args()

    cgmacros_bundle = Path("artifacts/bundle-cgmacros")
    if (cgmacros_bundle / "metadata.json").exists():
        os.environ.setdefault("AEGIS_BUNDLE_DIR", str(cgmacros_bundle))
        logger.info("Serving the CGMacros train-split bundle from %s", cgmacros_bundle)
    else:
        logger.warning(
            "No CGMacros bundle found. Run scripts/ingest_cgmacros.py then "
            "scripts/export_cgmacros_bundle.py for the real-data model; until "
            "then the synthetic-demo bundle serves and /health labels it."
        )

    logger.info("Initializing database and seeding synthetic demo patient profiles...")
    init_db()
    seed_database_if_empty()

    logger.info(
        "API on http://%s:%d (docs at /docs). Dashboard: cd services/frontend && npm run dev",
        args.host,
        args.port,
    )
    uvicorn.run("services.backend.main:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
