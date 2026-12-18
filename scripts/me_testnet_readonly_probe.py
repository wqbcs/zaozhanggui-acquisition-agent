"""Read-only probe of the configured ME Network EVM RPC through the backend chain module.

This script performs NO state-changing RPC calls and needs no funded wallet. It proves
that the exact RPC/parsing helpers used by the acquisition worker (`app.acquisition.chain`)
work against the real ME Network testnet endpoint: chain id, live block height, block
progress, gas price, latest block summary, missing-tx handling and explorer URL building.

Usage:
    backend/.venv/Scripts/python.exe scripts/me_testnet_readonly_probe.py \
        --rpc http://118.175.0.249:8545 --expected-chain-id 400 \
        --out docs/acquisition/evidence/me-testnet-readonly-probe.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.acquisition import chain

ABSENT_TX = "0x" + "ab" * 32


def probe(rpc: str, expected_chain_id: int, interval: float) -> dict[str, Any]:
    settings = SimpleNamespace(
        me_evm_rpc_url=rpc,
        me_evm_chain_id=expected_chain_id,
        me_explorer_tx_base_url="https://www.explorer-testnet.me/tx",
    )
    started = datetime.now(UTC)
    chain_id = chain.fetch_chain_id(settings)
    if chain_id != expected_chain_id:
        raise SystemExit(f"chain id mismatch: expected {expected_chain_id}, got {chain_id}")

    block_before = chain.fetch_block_number(settings)
    time.sleep(interval)
    block_after = chain.fetch_block_number(settings)

    gas_price_wei = chain._hex_to_int(chain._rpc(settings, "eth_gasPrice", []))
    raw_block = chain._rpc(settings, "eth_getBlockByNumber", ["latest", False])
    latest_block: dict[str, Any] = {}
    if isinstance(raw_block, dict):
        txs = raw_block.get("transactions")
        latest_block = {
            "number": chain._hex_to_int(raw_block.get("number")),
            "hash": raw_block.get("hash"),
            "timestamp": chain._hex_to_int(raw_block.get("timestamp")),
            "tx_count": len(txs) if isinstance(txs, list) else None,
        }

    tx_lookup = chain.fetch_transaction(settings, ABSENT_TX)
    receipt_lookup = chain.fetch_receipt(settings, ABSENT_TX)
    explorer_url = chain.explorer_tx_url(settings, ABSENT_TX)

    finished = datetime.now(UTC)
    return {
        "probe_started_utc": started.isoformat(),
        "probe_finished_utc": finished.isoformat(),
        "mode": "read-only (no transactions sent, no wallet or funds required)",
        "rpc_url": rpc,
        "chain_id": chain_id,
        "block_height_before": block_before,
        "block_height_after": block_after,
        "block_delta_over_interval": block_after - block_before,
        "sample_interval_seconds": interval,
        "gas_price_wei": gas_price_wei,
        "latest_block": latest_block,
        "absent_tx_probe": {
            "tx_hash": ABSENT_TX,
            "fetch_transaction_is_none": tx_lookup is None,
            "fetch_receipt_is_none": receipt_lookup is None,
            "explorer_url": explorer_url,
        },
        "helper": "backend/app/acquisition/chain.py (same RPC client and parsers used by the worker)",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", default="http://118.175.0.249:8545")
    parser.add_argument("--expected-chain-id", type=int, default=400)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    result = probe(args.rpc.rstrip("/"), args.expected_chain_id, args.interval)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())