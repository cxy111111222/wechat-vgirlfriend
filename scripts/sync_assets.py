"""手动同步 Poly Haven 资产库。

  python scripts/sync_assets.py
  python scripts/sync_assets.py --force --max 50
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.services.asset_sync import sync_polyhaven_library  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync CC0 assets from Poly Haven")
    parser.add_argument("--force", action="store_true", help="Ignore sync interval")
    parser.add_argument("--max", type=int, default=None, help="Max assets to download")
    args = parser.parse_args()
    stats = sync_polyhaven_library(force=args.force, max_assets=args.max)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
