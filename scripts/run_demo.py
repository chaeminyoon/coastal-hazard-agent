"""Launch Coastal Hazard Agent locally in synthetic demo mode."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run coastal-hazard-agent locally using synthetic GeoPackage + Parquet data.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--generate-only",
        action="store_true",
        help="Generate synthetic demo assets and exit without starting uvicorn.",
    )
    args = parser.parse_args()

    os.environ["COASTAL_DEMO_MODE"] = "1"
    os.environ.setdefault("COASTAL_LOCALE", "en")

    from coastal_web.config import Settings
    from coastal_web.demo_mode import ensure_demo_assets

    settings = Settings.from_env()
    settings.artifact_root.mkdir(parents=True, exist_ok=True)
    gpkg_path, parquet_path = ensure_demo_assets(
        settings.artifact_root / "demo_data",
        locale=settings.locale,
    )

    print(f"[demo] GeoPackage: {gpkg_path}")
    print(f"[demo] Parquet:    {parquet_path}")
    print("[demo] Regions:    Bayview Harbor District, Bayview Lighthouse District")

    if args.generate_only:
        return 0

    import uvicorn

    print(f"[demo] Starting API server at http://{args.host}:{args.port} (COASTAL_DEMO_MODE=1)")
    uvicorn.run("coastal_web.main:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
