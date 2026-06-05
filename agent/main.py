from __future__ import annotations

import argparse
import asyncio

from agent.client import WorkerAgent
from shared.config import load_config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a GPU cluster worker agent.")
    parser.add_argument("--node-id", required=True, help="Node id from config.yaml, for example pc2 or pc3.")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml.")
    parser.add_argument(
        "--control-plane-host",
        help="PC1 hostname or LAN IP for worker websocket connections. Overrides config.yaml.",
    )
    parser.add_argument(
        "--control-plane-port",
        type=int,
        help="PC1 control plane port for worker websocket connections. Overrides config.yaml.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    if args.control_plane_host or args.control_plane_port:
        config = config.model_copy(
            update={
                "cluster": config.cluster.model_copy(
                    update={
                        key: value
                        for key, value in {
                            "control_plane_host": args.control_plane_host,
                            "control_plane_port": args.control_plane_port,
                        }.items()
                        if value is not None
                    }
                )
            }
        )
    try:
        asyncio.run(WorkerAgent(config, args.node_id).run_forever())
    except KeyboardInterrupt:
        print(f"agent {args.node_id} stopped")


if __name__ == "__main__":
    main()
