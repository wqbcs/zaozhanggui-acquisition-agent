"""ME Network EVM chain facts: ABI encoding, receipt/event verification and read-only RPC.

Rules (see docs/01-架构设计.md §6):
- This module never signs or sends transactions. Private keys stay in the merchant wallet.
- RPC URLs (which may embed provider credentials) are never returned to callers or logged.
- Any RPC error raises ``ChainRPCError``; callers must never turn an error into success.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

from .keccak import keccak256

ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
BYTES32_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")

# Selectors and topics derived from the CampaignRewardVault ABI (evidence artifact in docs/).
_SIG_CREATE = "createCampaign(bytes32,uint128,uint32,uint64)"
_SIG_SETTLE = "settle(bytes32,bytes32,address)"
_EVENT_CREATED = "CampaignCreated(bytes32,address,uint256,uint256,uint32,uint64)"
_EVENT_REWARD = "RewardPaid(bytes32,bytes32,address,address,uint256)"
_EVENT_CLOSED = "CampaignClosed(bytes32,address)"
_EVENT_WITHDRAWN = "RemainderWithdrawn(bytes32,address,uint256)"

SELECTOR_CREATE = keccak256(_SIG_CREATE.encode()).hex()[:8]
SELECTOR_SETTLE = keccak256(_SIG_SETTLE.encode()).hex()[:8]
TOPIC_CREATED = "0x" + keccak256(_EVENT_CREATED.encode()).hex()
TOPIC_REWARD_PAID = "0x" + keccak256(_EVENT_REWARD.encode()).hex()
TOPIC_CAMPAIGN_CLOSED = "0x" + keccak256(_EVENT_CLOSED.encode()).hex()
TOPIC_REMAINDER_WITHDRAWN = "0x" + keccak256(_EVENT_WITHDRAWN.encode()).hex()


class ChainRPCError(RuntimeError):
    """Raised when the configured EVM RPC endpoint cannot answer."""


def normalize_address(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip().lower()
    return candidate if ADDRESS_RE.fullmatch(candidate) else None


def normalize_tx_hash(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip().lower()
    return candidate if TX_HASH_RE.fullmatch(candidate) else None


def normalize_bytes32(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip().lower()
    return candidate if BYTES32_RE.fullmatch(candidate) else None


def hex_bytes32(raw: bytes) -> str:
    if len(raw) != 32:
        raise ValueError("bytes32 requires 32 bytes")
    return "0x" + raw.hex()


def encode_word_int(value: int) -> str:
    if value < 0 or value >= 1 << 256:
        raise ValueError("uint256 out of range")
    return f"{value:064x}"


def encode_word_address(address: str) -> str:
    normalized = normalize_address(address)
    if normalized is None:
        raise ValueError("invalid address")
    return "0" * 24 + normalized[2:]


def encode_word_bytes32(raw: bytes) -> str:
    if len(raw) != 32:
        raise ValueError("bytes32 requires 32 bytes")
    return raw.hex()


def encode_create_campaign_calldata(campaign_key: bytes, reward_per_conversion: int,
                                    max_conversions: int, expires_at: int) -> str:
    if not 0 < reward_per_conversion < 1 << 128:
        raise ValueError("rewardPerConversion must fit uint128 and be positive")
    if not 0 < max_conversions < 1 << 32:
        raise ValueError("maxConversions must fit uint32 and be positive")
    if not 0 < expires_at < 1 << 64:
        raise ValueError("expiresAt must fit uint64")
    body = (
        encode_word_bytes32(campaign_key)
        + encode_word_int(reward_per_conversion)
        + encode_word_int(max_conversions)
        + encode_word_int(expires_at)
    )
    return "0x" + SELECTOR_CREATE + body


def encode_settle_calldata(campaign_key: bytes, conversion_hash: bytes, promoter_address: str) -> str:
    body = (
        encode_word_bytes32(campaign_key)
        + encode_word_bytes32(conversion_hash)
        + encode_word_address(promoter_address)
    )
    return "0x" + SELECTOR_SETTLE + body


def compute_conversion_hash(chain_id: int, contract_address: str, campaign_key: bytes,
                            conversion_id: UUID) -> bytes:
    """keccak256(abi.encode(uint256 chainId, address contract, bytes32 campaignKey, bytes32 conversionId)).

    The conversion UUID is the only random input; no personal or low-entropy data is hashed.
    """
    if chain_id <= 0:
        raise ValueError("chain_id must be positive")
    normalized = normalize_address(contract_address)
    if normalized is None:
        raise ValueError("invalid contract address")
    if len(campaign_key) != 32:
        raise ValueError("campaign_key must be 32 bytes")
    conversion_uuid = b"\x00" * 16 + conversion_id.bytes
    encoded = (
        encode_word_int(chain_id)
        + encode_word_address(normalized)
        + encode_word_bytes32(campaign_key)
        + encode_word_bytes32(conversion_uuid)
    )
    return keccak256(bytes.fromhex(encoded))


def explorer_tx_url(settings: Any, tx_hash: str | None) -> str | None:
    if not tx_hash:
        return None
    base = str(getattr(settings, "me_explorer_tx_base_url", "") or "").strip()
    if not base:
        return None
    normalized = normalize_tx_hash(tx_hash)
    if normalized is None:
        return None
    return base.rstrip("/") + "/" + normalized


def rpc_url(settings: Any) -> str:
    secret = getattr(settings, "me_evm_rpc_url", None)
    if secret is None:
        return ""
    value = secret.get_secret_value() if hasattr(secret, "get_secret_value") else str(secret)
    return value.strip()


def chain_configured(settings: Any) -> bool:
    return bool(
        getattr(settings, "acquisition_enabled", False)
        and getattr(settings, "me_evm_chain_id", None)
        and rpc_url(settings)
        and normalize_address(getattr(settings, "me_reward_contract_address", ""))
    )


def public_chain_config(settings: Any) -> dict[str, Any]:
    enabled = chain_configured(settings)
    if not enabled:
        return {
            "enabled": False,
            "network_name": "",
            "chain_id": None,
            "currency": {"name": "", "symbol": "", "decimals": int(getattr(settings, "me_native_currency_decimals", 18))},
            "contract_address": "",
            "explorer_tx_base_url": "",
            "public_rpc_url": None,
            "confirmations": int(getattr(settings, "me_tx_confirmations", 1)),
        }
    public_rpc = str(getattr(settings, "me_public_rpc_url", "") or "").strip() or None
    return {
        "enabled": True,
        "network_name": str(getattr(settings, "me_network_name", "") or "").strip(),
        "chain_id": int(settings.me_evm_chain_id),
        "currency": {
            "name": str(getattr(settings, "me_native_currency_name", "") or ""),
            "symbol": str(getattr(settings, "me_native_currency_symbol", "") or ""),
            "decimals": int(getattr(settings, "me_native_currency_decimals", 18)),
        },
        "contract_address": normalize_address(settings.me_reward_contract_address) or "",
        "explorer_tx_base_url": str(getattr(settings, "me_explorer_tx_base_url", "") or "").rstrip("/"),
        "public_rpc_url": public_rpc,
        "confirmations": int(getattr(settings, "me_tx_confirmations", 1)),
    }


def _rpc(settings: Any, method: str, params: list[Any], timeout: float = 8.0) -> Any:
    url = rpc_url(settings)
    if not url:
        raise ChainRPCError("RPC endpoint is not configured")
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    last_error: Exception | None = None
    for _attempt in range(2):
        try:
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
            if not isinstance(data, dict):
                raise ChainRPCError("RPC returned a non-object response")
            if data.get("error"):
                raise ChainRPCError("RPC returned an error object")
            return data.get("result")
        except ChainRPCError:
            raise
        except (httpx.HTTPError, ValueError, OSError, TypeError) as exc:
            last_error = exc
    raise ChainRPCError("RPC endpoint unavailable") from last_error


def _hex_to_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        return int(text, 16) if text.lower().startswith("0x") else int(text)
    raise ChainRPCError("unexpected numeric encoding from RPC")


def fetch_chain_id(settings: Any) -> int:
    return _hex_to_int(_rpc(settings, "eth_chainId", []))


def fetch_block_number(settings: Any) -> int:
    return _hex_to_int(_rpc(settings, "eth_blockNumber", []))


def fetch_transaction(settings: Any, tx_hash: str) -> dict[str, Any] | None:
    result = _rpc(settings, "eth_getTransactionByHash", [tx_hash])
    if result is None:
        return None
    if not isinstance(result, dict):
        raise ChainRPCError("unexpected transaction payload")
    return result


def fetch_receipt(settings: Any, tx_hash: str) -> dict[str, Any] | None:
    result = _rpc(settings, "eth_getTransactionReceipt", [tx_hash])
    if result is None:
        return None
    if not isinstance(result, dict):
        raise ChainRPCError("unexpected receipt payload")
    return result


@dataclass(frozen=True)
class TxVerdict:
    """Result of checking one receipt against expected contract/event facts.

    status is CONFIRMED, FAILED or PENDING (PENDING means not enough confirmations yet).
    """

    status: str
    error_code: str | None = None
    block_number: int | None = None
    confirmations: int = 0
    receipt_status: int | None = None


def _data_words(data: Any) -> list[int]:
    if not isinstance(data, str):
        return []
    text = data[2:] if data.lower().startswith("0x") else data
    if len(text) < 64:
        return []
    words: list[int] = []
    for offset in range(0, len(text) - 63, 64):
        try:
            words.append(int(text[offset:offset + 64], 16))
        except ValueError:
            return []
    return words


def _topic(value: Any) -> str:
    return value.lower() if isinstance(value, str) else ""


def _common_prefix_verdict(tx: dict[str, Any], receipt: dict[str, Any], *, contract_address: str,
                           wallet_address: str, latest_block: int, min_confirmations: int) -> tuple[TxVerdict | None, int, int]:
    """Check receipt status, contract target, sender and confirmations.

    Returns (verdict_if_decided, block_number, confirmations).
    """
    block_number = _hex_to_int(receipt.get("blockNumber"))
    confirmations = max(0, int(latest_block) - int(block_number) + 1) if latest_block else 0
    receipt_status = _hex_to_int(receipt.get("status"))
    if receipt_status == 0:
        return TxVerdict("FAILED", "ME_TX_REVERTED", block_number, confirmations, 0), block_number, confirmations
    to_address = normalize_address(tx.get("to")) if isinstance(tx.get("to"), str) else None
    if to_address != normalize_address(contract_address):
        return TxVerdict("FAILED", "ME_CONTRACT_MISMATCH", block_number, confirmations, receipt_status), block_number, confirmations
    from_address = normalize_address(tx.get("from")) if isinstance(tx.get("from"), str) else None
    if from_address != normalize_address(wallet_address):
        return TxVerdict("FAILED", "WALLET_ADDRESS_MISMATCH", block_number, confirmations, receipt_status), block_number, confirmations
    if confirmations < max(1, min_confirmations):
        return TxVerdict("PENDING", None, block_number, confirmations, receipt_status), block_number, confirmations
    return None, block_number, confirmations


def check_budget_receipt(*, campaign_key: bytes, wallet_address: str, contract_address: str,
                         reward_units: int, budget_units: int, max_conversions: int, expires_at_ts: int,
                         tx: dict[str, Any] | None, receipt: dict[str, Any] | None,
                         latest_block: int, min_confirmations: int) -> TxVerdict:
    """Validate the merchant's createCampaign transaction for a campaign budget."""
    if receipt is None or tx is None:
        return TxVerdict("PENDING")
    decided, block_number, confirmations = _common_prefix_verdict(
        tx, receipt, contract_address=contract_address, wallet_address=wallet_address,
        latest_block=latest_block, min_confirmations=min_confirmations)
    if decided is not None:
        return decided
    contract = normalize_address(contract_address)
    key_topic = "0x" + campaign_key.hex()
    wallet = normalize_address(wallet_address)
    logs = receipt.get("logs") if isinstance(receipt.get("logs"), list) else []
    for log in logs:
        if not isinstance(log, dict):
            continue
        if normalize_address(log.get("address") if isinstance(log.get("address"), str) else "") != contract:
            continue
        topics = log.get("topics") if isinstance(log.get("topics"), list) else []
        if len(topics) < 3 or _topic(topics[0]) != TOPIC_CREATED or _topic(topics[1]) != key_topic:
            continue
        merchant_topic = _topic(topics[2])
        merchant = "0x" + merchant_topic[-40:] if len(merchant_topic) == 66 else ""
        words = _data_words(log.get("data"))
        if len(words) < 4:
            return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)
        reward, budget, max_count, expires = words[0], words[1], words[2], words[3]
        if (merchant == wallet and reward == int(reward_units) and budget == int(budget_units)
                and max_count == int(max_conversions) and expires == int(expires_at_ts)):
            return TxVerdict("CONFIRMED", None, block_number, confirmations, 1)
        return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)
    return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)


def check_settlement_receipt(*, campaign_key: bytes, conversion_hash: bytes, promoter_address: str,
                             wallet_address: str, contract_address: str, amount_units: int,
                             tx: dict[str, Any] | None, receipt: dict[str, Any] | None,
                             latest_block: int, min_confirmations: int) -> TxVerdict:
    """Validate the merchant's settle transaction for one conversion reward."""
    if receipt is None or tx is None:
        return TxVerdict("PENDING")
    decided, block_number, confirmations = _common_prefix_verdict(
        tx, receipt, contract_address=contract_address, wallet_address=wallet_address,
        latest_block=latest_block, min_confirmations=min_confirmations)
    if decided is not None:
        return decided
    contract = normalize_address(contract_address)
    key_topic = "0x" + campaign_key.hex()
    hash_topic = "0x" + conversion_hash.hex()
    promoter_topic = "0x" + encode_word_address(promoter_address)
    wallet = normalize_address(wallet_address)
    logs = receipt.get("logs") if isinstance(receipt.get("logs"), list) else []
    for log in logs:
        if not isinstance(log, dict):
            continue
        if normalize_address(log.get("address") if isinstance(log.get("address"), str) else "") != contract:
            continue
        topics = log.get("topics") if isinstance(log.get("topics"), list) else []
        if (len(topics) < 4 or _topic(topics[0]) != TOPIC_REWARD_PAID
                or _topic(topics[1]) != key_topic or _topic(topics[2]) != hash_topic
                or _topic(topics[3]) != promoter_topic):
            continue
        words = _data_words(log.get("data"))
        if len(words) < 2:
            return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)
        merchant = "0x" + f"{words[0]:064x}"[-40:]
        amount = words[1]
        if merchant == wallet and amount == int(amount_units):
            return TxVerdict("CONFIRMED", None, block_number, confirmations, 1)
        return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)
    return TxVerdict("FAILED", "ME_TX_EVENT_MISMATCH", block_number, confirmations, 1)