"""Create a consistent backup of a PyCAM Web data directory."""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from cam.storage import Store


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Back up the PyCAM Web SQLite database and data files.")
    default_data = os.environ.get("CAM_DATA_DIR") or str(
        Path(__file__).resolve().parents[3] / "data")
    parser.add_argument("--data-dir", default=default_data,
                        help="PyCAM Web data directory (default: CAM_DATA_DIR or repo/data)")
    parser.add_argument("--output", required=True,
                        help="Destination directory for the timestamped backup")
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir).resolve()
    db_path = data_dir / "cam.db"
    if not db_path.exists():
        parser.error("No database found at {}".format(db_path))
    store = Store(db_path, data_dir)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = Path(args.output).resolve() / "pycam-backup-{}".format(stamp)
    store.backup_to(target)
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
