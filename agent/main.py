from __future__ import annotations

import argparse
import asyncio

from agent.client import WorkerAgent
from shared.config import load_config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a GPU cluster worker agent.")
    parser.add_argument("--node-id", required=True, help="Node id from config.yaml, for example pc2 or pc3.")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    try:
        asyncio.run(WorkerAgent(config, args.node_id).run_forever())
    except KeyboardInterrupt:
        print(f"agent {args.node_id} stopped")


if __name__ == "__main__":
    main()
