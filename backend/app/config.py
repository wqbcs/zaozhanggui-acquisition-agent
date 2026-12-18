from functools import lru_cache

from pathlib import Path
import re
from urllib.parse import urlsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://agent:agent@db:5432/agent"
    database_mode: str = "external"
    database_pool_size: int = Field(default=3, ge=1, le=10)
    database_max_overflow: int = Field(default=1, ge=0, le=5)
    session_secret: SecretStr = SecretStr("")
    app_public_origin: str = "http://localhost:8080"
    static_files_dir: str | None = None
    demo_only: bool = True
    mock_enabled: bool = True
    bootstrap_owner_login: str | None = None
    bootstrap_owner_password: SecretStr | None = None
    bootstrap_admin_login: str | None = None
    bootstrap_admin_password: SecretStr | None = None
    douyin_client_key: SecretStr | None = None
    douyin_client_secret: SecretStr | None = None
    douyin_credential_version: str = "NONE"
    credential_encryption_key: SecretStr | None = None
    douyin_open_base: str = "https://open.douyin.com"
    douyin_oauth_redirect_uri: str | None = None
    douyin_oauth_scope: str = ""
    douyin_transport_verified: bool = False
    fixtures_dir: Path = Path(__file__).resolve().parents[2] / "docs" / "contracts" / "douyin"
    llm_provider: str = "stub"
    llm_api_key: SecretStr | None = None
    llm_model: str = "deterministic"
    llm_base_url: str | None = None
    llm_timeout_seconds: float = 30.0
    llm_task_token_budget: int = 14_000
    llm_task_cost_budget: float = 0.50
    model_config_encryption_key: SecretStr | None = None
    merchant_local_vision_url: str | None = None
    merchant_local_vision_model: str | None = None
    merchant_local_asr_model_path: Path | None = None
    media_enabled: bool = False
    media_kill_switch: bool = False
    media_api_key: SecretStr | None = None
    media_base_url: str = "https://api.openai-next.com/v1"
    media_storage_dir: Path = Path("/mnt/workspace/zaozhanggui/media")
    media_image_model: str = "gpt-image-2"
    media_video_model: str = "MiniMax-H3"
    media_daily_call_limit: int = Field(default=20, ge=1, le=1000)
    media_storage_limit_mb: int = Field(default=2048, ge=100, le=102400)
    media_ffmpeg_threads: int = Field(default=1, ge=1, le=2)
    # Acquisition agent + ME Network reward settlement (default OFF; see docs/01-架构设计.md §11)
    acquisition_enabled: bool = False
    me_network_name: str = ""
    me_evm_chain_id: int | None = None
    me_evm_rpc_url: SecretStr | None = None
    me_public_rpc_url: str | None = None
    me_explorer_tx_base_url: str = ""
    me_reward_contract_address: str = ""
    me_native_currency_name: str = ""
    me_native_currency_symbol: str = ""
    me_native_currency_decimals: int = Field(default=18, ge=0, le=36)
    me_tx_confirmations: int = Field(default=1, ge=1, le=64)
    acquisition_public_rate_limit: int = Field(default=20, ge=1, le=600)
    acquisition_retention_days: int = Field(default=30, ge=1, le=3650)

    def validate_runtime(self) -> None:
        if len(self.session_secret.get_secret_value()) < 32:
            raise ValueError("SESSION_SECRET 至少需要 32 个字符")
        origin = urlsplit(self.app_public_origin)
        if (origin.scheme not in {"http", "https"} or not origin.hostname or origin.username
                or origin.password or origin.path not in {"", "/"} or origin.query or origin.fragment):
            raise ValueError("APP_PUBLIC_ORIGIN 必须为无路径的完整 HTTP/HTTPS 源地址")
        if self.app_env == "production" and origin.scheme != "https":
            raise ValueError("生产环境必须使用 HTTPS")
        if self.database_mode not in {"embedded", "external"}:
            raise ValueError("DATABASE_MODE 只能为 embedded 或 external")
        if self.douyin_oauth_redirect_uri:
            target = urlsplit(self.douyin_oauth_redirect_uri)
            if (target.scheme not in {"http", "https"} or not target.hostname or target.username
                    or target.password or target.query or target.fragment):
                raise ValueError("DOUYIN_OAUTH_REDIRECT_URI 必须为无参数、无片段的完整 HTTP/HTTPS 地址")
            if self.app_env == "production" and target.scheme != "https":
                raise ValueError("生产环境抖音授权回调必须使用 HTTPS")
        if self.app_env == "production" and urlsplit(self.douyin_open_base).scheme != "https":
            raise ValueError("生产环境 DOUYIN_OPEN_BASE 必须使用 HTTPS")
        if self.acquisition_enabled:
            if not self.me_network_name.strip():
                raise ValueError("启用获客功能时 ME_NETWORK_NAME 必填")
            if self.me_evm_chain_id is None or self.me_evm_chain_id <= 0:
                raise ValueError("启用获客功能时 ME_EVM_CHAIN_ID 必须为正整数")
            rpc = self.me_evm_rpc_url.get_secret_value().strip() if self.me_evm_rpc_url else ""
            parsed_rpc = urlsplit(rpc)
            if parsed_rpc.scheme not in {"http", "https"} or not parsed_rpc.hostname:
                raise ValueError("启用获客功能时 ME_EVM_RPC_URL 必须为有效的 HTTP(S) 地址")
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", self.me_reward_contract_address.strip()):
                raise ValueError("启用获客功能时 ME_REWARD_CONTRACT_ADDRESS 必须为 0x 开头的 40 位十六进制合约地址")
            if self.me_explorer_tx_base_url:
                explorer = urlsplit(self.me_explorer_tx_base_url)
                if explorer.scheme not in {"http", "https"} or not explorer.hostname or explorer.query or explorer.fragment:
                    raise ValueError("ME_EXPLORER_TX_BASE_URL 必须为不含查询参数和片段的 HTTP(S) 地址")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
