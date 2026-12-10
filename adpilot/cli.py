import argparse
import json
from datetime import date
from pathlib import Path

from adpilot.db import connect, migrate
from adpilot.jobs import run_daily
from adpilot.mock import PUBLIC_SEED, sample_csv, seed_demo


def main():
    parser = argparse.ArgumentParser(description="AdPilot dataset and deployment commands")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    seed = commands.add_parser("seed")
    seed.add_argument("--seed", type=int, default=PUBLIC_SEED)
    daily = commands.add_parser("daily")
    daily.add_argument("--through", type=date.fromisoformat)
    samples = commands.add_parser("samples")
    samples.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "samples":
        args.directory.mkdir(parents=True, exist_ok=True)
        for platform in ("qianchuan", "juguang"):
            (args.directory / f"{platform}.csv").write_text(sample_csv(platform), encoding="utf-8-sig", newline="")
        print(f"Sample CSVs: {args.directory}")
        return
    if args.command in ("migrate", "seed"):
        migrate()
    if args.command != "migrate":
        with connect() as conn:
            result = seed_demo(conn, seed=args.seed) if args.command == "seed" else run_daily(conn, args.through)
        print(json.dumps(result, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
