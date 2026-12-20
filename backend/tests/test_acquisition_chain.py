"""Pure unit tests for acquisition.chain and acquisition.keccak (no database, no network).

These lock the ABI selectors / event topics / calldata layout against the deployed
CampaignRewardVault artifact and exercise every verdict branch of the receipt checker.
"""
import uuid
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from app.acquisition import chain
from app.acquisition.keccak import keccak256

CONTRACT = "0x5fbdb2315678afecb367f032d93f642f64180aa3"
WALLET = "0xd3643aee3cbae320b273a30d18dbfe5d1517a6d5"
PROMOTER = "0x2ab2b4e342b59bedd90204c1294b9f47abb560cd"
CAMPAIGN_KEY = bytes.fromhex("11" * 32)
CONVERSION_HASH = bytes.fromhex("22" * 32)
TX_HASH = "0x" + "ab" * 32


def _settings(**over):
    base = {"acquisition_enabled": True, "me_evm_chain_id": 400, "me_evm_rpc_url": SecretStr("http://127.0.0.1:8545"),
            "me_public_rpc_url": "http://127.0.0.1:8545", "me_explorer_tx_base_url": "https://www.explorer-testnet.me/tx/",
            "me_reward_contract_address": CONTRACT, "me_network_name": "ME Network Testnet",
            "me_native_currency_name": "MEC", "me_native_currency_symbol": "MEC", "me_native_currency_decimals": 18,
            "me_tx_confirmations": 1}
    base.update(over)
    return SimpleNamespace(**base)


def _budget_log(*, contract=CONTRACT, reward=10**18, budget=5 * 10**18, max_count=5, expires=1_900_000_000,
                merchant=WALLET, key=CAMPAIGN_KEY):
    data = "0x" + "".join(f"{word:064x}" for word in (reward, budget, max_count, expires))
    return {
        "address": contract,
        "topics": [chain.TOPIC_CREATED, "0x" + key.hex(), "0x" + "0" * 24 + merchant[2:]],
        "data": data,
    }


def _settle_log(*, contract=CONTRACT, merchant=WALLET, amount=10**18, promoter=PROMOTER,
                key=CAMPAIGN_KEY, conversion=CONVERSION_HASH):
    data = "0x" + f"{int('0' * 24 + merchant[2:], 16):064x}" + f"{amount:064x}"
    return {
        "address": contract,
        "topics": [chain.TOPIC_REWARD_PAID, "0x" + key.hex(), "0x" + conversion.hex(),
                   "0x" + chain.encode_word_address(promoter)],
        "data": data,
    }


def _tx_receipt(logs, *, status=1, block=100, tx_from=WALLET, tx_to=CONTRACT):
    tx = {"hash": TX_HASH, "from": tx_from, "to": tx_to, "blockNumber": hex(block)}
    receipt = {"transactionHash": TX_HASH, "status": hex(status), "blockNumber": hex(block), "logs": logs}
    return tx, receipt


def _budget_verdict(tx, receipt, *, latest_block=100, min_confirmations=1, **over):
    params = {"campaign_key": CAMPAIGN_KEY, "wallet_address": WALLET, "contract_address": CONTRACT,
              "reward_units": 10**18, "budget_units": 5 * 10**18, "max_conversions": 5, "expires_at_ts": 1_900_000_000,
              "tx": tx, "receipt": receipt, "latest_block": latest_block, "min_confirmations": min_confirmations}
    params.update(over)
    return chain.check_budget_receipt(**params)


def _settle_verdict(tx, receipt, *, latest_block=100, min_confirmations=1, **over):
    params = {"campaign_key": CAMPAIGN_KEY, "conversion_hash": CONVERSION_HASH, "promoter_address": PROMOTER,
              "wallet_address": WALLET, "contract_address": CONTRACT, "amount_units": 10**18, "tx": tx, "receipt": receipt,
              "latest_block": latest_block, "min_confirmations": min_confirmations}
    params.update(over)
    return chain.check_settlement_receipt(**params)


# ---------------------------------------------------------------------------
# keccak + ABI facts
# ---------------------------------------------------------------------------

def test_pure_python_keccak_matches_known_vectors():
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak256(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    # multi-block input (>136 bytes rate for keccak-256)
    assert len(keccak256(b"x" * 200)) == 32
    assert keccak256(b"x" * 200) != keccak256(b"x" * 201)


def test_selectors_and_topics_match_contract_artifact():
    assert chain.SELECTOR_CREATE == "8cbbe80c"
    assert chain.SELECTOR_SETTLE == "643e581f"
    assert chain.TOPIC_CREATED == "0x23bd2e3b1182b8e1f7b6cf834eaad6c4e04ba86538ceb77c19b6cee97b234652"
    assert chain.TOPIC_REWARD_PAID == "0x62c3507d620316b130bd1451e264763f5d7674d230224958d3e2c5ceebac259f"
    assert chain.TOPIC_CAMPAIGN_CLOSED == "0x3f3339f8794d1bfb806c618a74d02f8393885d62139c8bc23d96c7247e6261d6"
    assert chain.TOPIC_REMAINDER_WITHDRAWN == "0xe1470ea1203ed5c5293d5171e9c7dd321c8754e89e9b30c5f4e67a05a0a54252"


def test_encode_create_campaign_calldata_layout():
    data = chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 10**18, 5, 1_900_000_000)
    assert data.startswith("0x8cbbe80c")
    body = data[10:]
    assert len(body) == 64 * 4
    assert body[0:64] == "11" * 32
    assert int(body[64:128], 16) == 10**18
    assert int(body[128:192], 16) == 5
    assert int(body[192:256], 16) == 1_900_000_000


def test_encode_create_campaign_rejects_out_of_range_values():
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 0, 5, 1)
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 1 << 128, 5, 1)
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 1, 0, 1)
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 1, 1 << 32, 1)
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(CAMPAIGN_KEY, 1, 1, 0)
    with pytest.raises(ValueError):
        chain.encode_create_campaign_calldata(b"short", 1, 1, 1)


def test_encode_settle_calldata_layout_and_case_insensitive_address():
    data = chain.encode_settle_calldata(CAMPAIGN_KEY, CONVERSION_HASH, PROMOTER.upper().replace("0X", "0x"))
    assert data.startswith("0x643e581f")
    body = data[10:]
    assert len(body) == 64 * 3
    assert body[0:64] == "11" * 32
    assert body[64:128] == "22" * 32
    assert body[128:192] == "0" * 24 + PROMOTER[2:]
    with pytest.raises(ValueError):
        chain.encode_settle_calldata(CAMPAIGN_KEY, CONVERSION_HASH, "0x1234")


def test_compute_conversion_hash_is_deterministic_and_domain_separated():
    conversion_id = uuid.UUID("12345678-1234-5678-1234-567812345678")
    digest = chain.compute_conversion_hash(400, CONTRACT, CAMPAIGN_KEY, conversion_id)
    assert len(digest) == 32
    # checksum/case of the contract address must not change the hash
    assert chain.compute_conversion_hash(400, CONTRACT.upper().replace("0X", "0x"), CAMPAIGN_KEY, conversion_id) == digest
    assert chain.compute_conversion_hash(401, CONTRACT, CAMPAIGN_KEY, conversion_id) != digest
    assert chain.compute_conversion_hash(400, "0x" + "00" * 20, CAMPAIGN_KEY, conversion_id) != digest
    assert chain.compute_conversion_hash(400, CONTRACT, b"\x33" * 32, conversion_id) != digest
    assert chain.compute_conversion_hash(400, CONTRACT, CAMPAIGN_KEY, uuid.uuid4()) != digest
    with pytest.raises(ValueError):
        chain.compute_conversion_hash(0, CONTRACT, CAMPAIGN_KEY, conversion_id)
    with pytest.raises(ValueError):
        chain.compute_conversion_hash(400, "bad", CAMPAIGN_KEY, conversion_id)
    with pytest.raises(ValueError):
        chain.compute_conversion_hash(400, CONTRACT, b"short", conversion_id)


def test_normalizers_and_explorer_url():
    assert chain.normalize_address(" 0xD3643AEE3cBaE320b273A30d18dbfe5D1517A6D5 ") == WALLET
    assert chain.normalize_address("0x1234") is None
    assert chain.normalize_address(None) is None
    assert chain.normalize_tx_hash(TX_HASH.upper().replace("0X", "0x")) == TX_HASH
    assert chain.normalize_tx_hash("0x1234") is None
    assert chain.normalize_bytes32("0x" + "AB" * 32) == "0x" + "ab" * 32
    assert chain.normalize_bytes32("0xzz") is None

    settings = _settings()
    assert chain.explorer_tx_url(settings, TX_HASH) == f"https://www.explorer-testnet.me/tx/{TX_HASH}"
    assert chain.explorer_tx_url(settings, None) is None
    assert chain.explorer_tx_url(settings, "0xbad") is None
    assert chain.explorer_tx_url(_settings(me_explorer_tx_base_url=""), TX_HASH) is None


def test_rpc_url_is_read_from_secret_and_never_stringified():
    secret = SecretStr("http://user:pass@127.0.0.1:8545/token")
    settings = _settings(me_evm_rpc_url=secret)
    assert chain.rpc_url(settings) == "http://user:pass@127.0.0.1:8545/token"
    assert chain.rpc_url(_settings(me_evm_rpc_url=None)) == ""
    assert chain.chain_configured(settings) is True
    assert chain.chain_configured(_settings(acquisition_enabled=False)) is False
    assert chain.chain_configured(_settings(me_reward_contract_address="")) is False
    assert chain.chain_configured(_settings(me_evm_rpc_url=None)) is False


def test_public_chain_config_redacts_when_disabled():
    disabled = chain.public_chain_config(_settings(acquisition_enabled=False))
    assert disabled["enabled"] is False and disabled["chain_id"] is None and disabled["contract_address"] == ""
    assert disabled["public_rpc_url"] is None
    enabled = chain.public_chain_config(_settings(me_explorer_tx_base_url="https://www.explorer-testnet.me/tx/"))
    assert enabled["enabled"] is True and enabled["chain_id"] == 400
    assert enabled["contract_address"] == CONTRACT
    assert enabled["explorer_tx_base_url"] == "https://www.explorer-testnet.me/tx"
    assert enabled["currency"] == {"name": "MEC", "symbol": "MEC", "decimals": 18}
    assert "127.0.0.1:8545" in enabled["public_rpc_url"]
    # the server-only RPC secret must not be exposed anywhere in the public payload
    assert "secret" not in str(enabled).lower()
    no_public = chain.public_chain_config(_settings(me_public_rpc_url=None))
    assert no_public["public_rpc_url"] is None


# ---------------------------------------------------------------------------
# budget receipt verdicts
# ---------------------------------------------------------------------------

def test_budget_verdict_confirmed_on_matching_event():
    tx, receipt = _tx_receipt([{"address": "0x" + "99" * 20, "topics": [], "data": "0x"}, _budget_log()])
    verdict = _budget_verdict(tx, receipt, latest_block=105)
    assert verdict.status == "CONFIRMED"
    assert verdict.error_code is None
    assert verdict.block_number == 100
    assert verdict.confirmations == 6
    assert verdict.receipt_status == 1


def test_budget_verdict_pending_when_missing_or_not_enough_confirmations():
    assert _budget_verdict(None, None).status == "PENDING"
    tx, receipt = _tx_receipt([_budget_log()])
    assert _budget_verdict(tx, None).status == "PENDING"
    assert _budget_verdict(None, receipt).status == "PENDING"
    # 3 confirmations required, latest block 102 gives 3 -> confirmed; 101 gives 2 -> pending
    assert _budget_verdict(tx, receipt, latest_block=102, min_confirmations=3).status == "CONFIRMED"
    pending = _budget_verdict(tx, receipt, latest_block=101, min_confirmations=3)
    assert pending.status == "PENDING" and pending.confirmations == 2 and pending.error_code is None


def test_budget_verdict_failure_branches():
    tx, receipt = _tx_receipt([_budget_log()], status=0)
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_REVERTED"

    tx, receipt = _tx_receipt([_budget_log()], tx_to="0x" + "99" * 20)
    assert _budget_verdict(tx, receipt).error_code == "ME_CONTRACT_MISMATCH"

    tx, receipt = _tx_receipt([_budget_log()], tx_from="0x" + "99" * 20)
    assert _budget_verdict(tx, receipt).error_code == "WALLET_ADDRESS_MISMATCH"

    tx, receipt = _tx_receipt([_budget_log()])
    assert _budget_verdict(tx, receipt, reward_units=2 * 10**18).error_code == "ME_TX_EVENT_MISMATCH"
    assert _budget_verdict(tx, receipt, budget_units=6 * 10**18).error_code == "ME_TX_EVENT_MISMATCH"
    assert _budget_verdict(tx, receipt, max_conversions=6).error_code == "ME_TX_EVENT_MISMATCH"
    assert _budget_verdict(tx, receipt, expires_at_ts=1_900_000_001).error_code == "ME_TX_EVENT_MISMATCH"
    assert _budget_verdict(tx, receipt, campaign_key=b"\x44" * 32).error_code == "ME_TX_EVENT_MISMATCH"
    assert _budget_verdict(tx, receipt, wallet_address=PROMOTER).error_code == "WALLET_ADDRESS_MISMATCH"

    tx, receipt = _tx_receipt([_budget_log(merchant=PROMOTER)])
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    tx, receipt = _tx_receipt([_budget_log(contract="0x" + "99" * 20)])
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    tx, receipt = _tx_receipt([])
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    tx, receipt = _tx_receipt([{"address": CONTRACT, "topics": [chain.TOPIC_CREATED], "data": "0x"}])
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    short_log = _budget_log()
    short_log["data"] = "0x" + "00" * 32
    tx, receipt = _tx_receipt([short_log])
    assert _budget_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"


# ---------------------------------------------------------------------------
# settlement receipt verdicts
# ---------------------------------------------------------------------------

def test_settlement_verdict_confirmed_on_matching_reward_paid():
    tx, receipt = _tx_receipt([_settle_log()], block=200)
    verdict = _settle_verdict(tx, receipt, latest_block=201)
    assert verdict.status == "CONFIRMED" and verdict.error_code is None
    assert verdict.block_number == 200 and verdict.confirmations == 2


def test_settlement_verdict_pending_and_failure_branches():
    assert _settle_verdict(None, None).status == "PENDING"
    tx, receipt = _tx_receipt([_settle_log()])
    assert _settle_verdict(tx, receipt, latest_block=100, min_confirmations=2).status == "PENDING"

    short = _settle_log()
    short["data"] = "0x" + "00" * 32
    tx, receipt = _tx_receipt([short])
    assert _settle_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    for over in ({"amount_units": 2 * 10**18}, {"promoter_address": WALLET},
                 {"conversion_hash": b"\x55" * 32}, {"campaign_key": b"\x66" * 32}):
        tx, receipt = _tx_receipt([_settle_log()])
        assert _settle_verdict(tx, receipt, **over).error_code == "ME_TX_EVENT_MISMATCH"

    tx, receipt = _tx_receipt([_settle_log(merchant=PROMOTER)])
    assert _settle_verdict(tx, receipt).error_code == "ME_TX_EVENT_MISMATCH"

    tx, receipt = _tx_receipt([_settle_log()], status=0)
    assert _settle_verdict(tx, receipt).error_code == "ME_TX_REVERTED"

    tx, receipt = _tx_receipt([_settle_log()], tx_to="0x" + "99" * 20)
    assert _settle_verdict(tx, receipt).error_code == "ME_CONTRACT_MISMATCH"

    tx, receipt = _tx_receipt([_settle_log()], tx_from="0x" + "99" * 20)
    assert _settle_verdict(tx, receipt).error_code == "WALLET_ADDRESS_MISMATCH"


def test_settlement_ignores_unrelated_logs_and_mixed_case_topics():
    unrelated = {"address": CONTRACT, "topics": [chain.TOPIC_CREATED], "data": "0x"}
    log = _settle_log()
    log["topics"] = ["0x" + t[2:].upper() if i == 0 else t.upper().replace("0X", "0x")
                     for i, t in enumerate(log["topics"])]
    log["address"] = CONTRACT.upper().replace("0X", "0x")
    tx, receipt = _tx_receipt([unrelated, "not-a-dict", log])
    assert _settle_verdict(tx, receipt).status == "CONFIRMED"


# ---------------------------------------------------------------------------
# JSON-RPC transport behavior
# ---------------------------------------------------------------------------

class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_rpc_retries_transport_errors_then_succeeds(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            calls.append(kwargs)
            self.attempts = 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, url, json):
            self.attempts += 1
            if len(calls) == 1:
                raise httpx.ConnectError("first attempt fails")
            assert json["method"] == "eth_chainId" and url == "http://127.0.0.1:8545"
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": "0x190"})

    monkeypatch.setattr(chain.httpx, "Client", FakeClient)
    assert chain.fetch_chain_id(_settings()) == 400
    assert len(calls) == 2
    assert calls[0]["trust_env"] is False


def test_rpc_errors_are_never_turned_into_results(monkeypatch):
    class ErrorClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, url, json):
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "boom"}})

    monkeypatch.setattr(chain.httpx, "Client", ErrorClient)
    with pytest.raises(chain.ChainRPCError):
        chain.fetch_block_number(_settings())

    class DownClient(ErrorClient):
        def post(self, url, json):
            raise httpx.ReadTimeout("slow rpc")

    monkeypatch.setattr(chain.httpx, "Client", DownClient)
    with pytest.raises(chain.ChainRPCError):
        chain.fetch_receipt(_settings(), TX_HASH)

    with pytest.raises(chain.ChainRPCError):
        chain.fetch_chain_id(_settings(me_evm_rpc_url=None))


def test_rpc_null_result_means_not_found(monkeypatch):
    class NullClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, url, json):
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": None})

    monkeypatch.setattr(chain.httpx, "Client", NullClient)
    assert chain.fetch_receipt(_settings(), TX_HASH) is None
    assert chain.fetch_transaction(_settings(), TX_HASH) is None

    class ListClient(NullClient):
        def post(self, url, json):
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": []})

    monkeypatch.setattr(chain.httpx, "Client", ListClient)
    with pytest.raises(chain.ChainRPCError):
        chain.fetch_receipt(_settings(), TX_HASH)


def test_hex_to_int_accepts_rpc_encodings():
    assert chain._hex_to_int(None) == 0
    assert chain._hex_to_int("0x190") == 400
    assert chain._hex_to_int("400") == 400
    assert chain._hex_to_int(12) == 12
    with pytest.raises(chain.ChainRPCError):
        chain._hex_to_int(["not", "a", "number"])