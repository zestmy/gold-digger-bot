"""Configuration module for Gold Digger Bot.

Loads environment variables from .env file and provides typed configuration.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load .env file from project root
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)


def get_env(key: str, default: Optional[str] = None, required: bool = False) -> Optional[str]:
    """Get environment variable with optional default and required validation."""
    value = os.getenv(key, default)
    if required and value is None:
        raise ValueError(f"Required environment variable {key} is not set")
    return value


def get_env_int(key: str, default: int) -> int:
    """Get environment variable as integer."""
    value = os.getenv(key)
    return int(value) if value else default


def get_env_float(key: str, default: float) -> float:
    """Get environment variable as float."""
    value = os.getenv(key)
    return float(value) if value else default


def get_env_bool(key: str, default: bool = False) -> bool:
    """Get environment variable as boolean."""
    value = os.getenv(key)
    if value is None:
        return default
    return value.lower() in ("true", "1", "yes", "on")


@dataclass
class DatabaseConfig:
    """Database connection configuration."""

    host: str
    port: int
    database: str
    username: str
    password: str

    @property
    def url(self) -> str:
        """Get SQLAlchemy database URL."""
        return f"mysql+pymysql://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        """Create config from environment variables."""
        return cls(
            host=get_env("DB_HOST", "127.0.0.1"),
            port=get_env_int("DB_PORT", 3306),
            database=get_env("DB_DATABASE", "gold_digger"),
            username=get_env("DB_USERNAME", "root"),
            password=get_env("DB_PASSWORD", ""),
        )


@dataclass
class MT5Config:
    """MetaTrader 5 connection configuration."""

    account: int
    password: str
    server: str

    @classmethod
    def from_env(cls) -> "MT5Config":
        """Create config from environment variables."""
        account_str = get_env("MT5_ACCOUNT", required=True)
        return cls(
            account=int(account_str) if account_str else 0,
            password=get_env("MT5_PASSWORD", required=True) or "",
            server=get_env("MT5_SERVER", "Octa-Demo") or "Octa-Demo",
        )


@dataclass
class TradingConfig:
    """Trading parameters configuration."""

    symbol: str
    entry_timeframe: str
    trend_timeframe: str
    default_risk_percent: float
    max_daily_loss_percent: float
    max_concurrent_trades: int

    @classmethod
    def from_env(cls) -> "TradingConfig":
        """Create config from environment variables."""
        return cls(
            symbol=get_env("DEFAULT_SYMBOL", "XAUUSD") or "XAUUSD",
            entry_timeframe=get_env("ENTRY_TIMEFRAME", "M15") or "M15",
            trend_timeframe=get_env("TREND_TIMEFRAME", "H1") or "H1",
            default_risk_percent=get_env_float("DEFAULT_RISK_PERCENT", 1.0),
            max_daily_loss_percent=get_env_float("MAX_DAILY_LOSS_PERCENT", 3.0),
            max_concurrent_trades=get_env_int("MAX_CONCURRENT_TRADES", 3),
        )


@dataclass
class BotConfig:
    """Bot runtime configuration."""

    user_id: int
    log_level: str
    demo_mode: bool

    @classmethod
    def from_env(cls) -> "BotConfig":
        """Create config from environment variables."""
        return cls(
            user_id=get_env_int("BOT_USER_ID", 1),
            log_level=get_env("LOG_LEVEL", "INFO") or "INFO",
            demo_mode=get_env_bool("DEMO_MODE", False),
        )


@dataclass
class Config:
    """Main configuration container."""

    database: DatabaseConfig
    mt5: MT5Config
    trading: TradingConfig
    bot: BotConfig

    @classmethod
    def load(cls) -> "Config":
        """Load all configuration from environment."""
        return cls(
            database=DatabaseConfig.from_env(),
            mt5=MT5Config.from_env(),
            trading=TradingConfig.from_env(),
            bot=BotConfig.from_env(),
        )


# Global config instance - loaded on import
# Use try/except to allow importing module without full config (e.g., for tests)
try:
    config = Config.load()
except ValueError:
    # Config will be None if required env vars are missing
    config = None
