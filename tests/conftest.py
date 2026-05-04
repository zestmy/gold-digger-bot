"""Pytest configuration and fixtures."""

import os
import sys
from pathlib import Path

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set test environment variables before importing modules
os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("DB_PORT", "3306")
os.environ.setdefault("DB_DATABASE", "gold_digger_test")
os.environ.setdefault("DB_USERNAME", "root")
os.environ.setdefault("DB_PASSWORD", "")
os.environ.setdefault("MT5_ACCOUNT", "12345")
os.environ.setdefault("MT5_PASSWORD", "test_password")
os.environ.setdefault("MT5_SERVER", "Test-Server")
os.environ.setdefault("BOT_USER_ID", "1")
os.environ.setdefault("LOG_LEVEL", "DEBUG")
os.environ.setdefault("DEMO_MODE", "true")


@pytest.fixture(scope="session")
def test_config():
    """Provide test configuration."""
    return {
        "user_id": 1,
        "symbol": "XAUUSD",
        "demo_mode": True,
    }


@pytest.fixture
def mock_mt5():
    """Create mock MT5 connection."""
    from unittest.mock import MagicMock

    mock = MagicMock()
    mock.is_connected = True
    mock.get_account_info.return_value = MagicMock(
        login=12345,
        server="Test-Server",
        balance=10000.0,
        equity=10000.0,
        margin=0.0,
        margin_free=10000.0,
        margin_level=0.0,
        leverage=100,
        currency="USD",
        name="Test Account",
        company="Test Broker",
    )
    return mock
