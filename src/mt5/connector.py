"""MetaTrader 5 connection management.

Handles MT5 terminal initialization, login, and connection lifecycle.
"""

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import MetaTrader5 as mt5

from src.config import config


@dataclass
class AccountInfo:
    """MT5 account information snapshot."""

    login: int
    server: str
    balance: float
    equity: float
    margin: float
    free_margin: float
    margin_level: float
    leverage: int
    currency: str
    name: str
    company: str


class MT5ConnectorError(Exception):
    """Custom exception for MT5 connection errors."""

    pass


class MT5Connector:
    """MetaTrader 5 connection manager.

    Handles:
    - Terminal initialization
    - Account authentication
    - Connection monitoring
    - Automatic reconnection
    """

    def __init__(
        self,
        account: Optional[int] = None,
        password: Optional[str] = None,
        server: Optional[str] = None,
    ):
        """Initialize connector with credentials.

        Args:
            account: MT5 account number (optional, uses config if not provided)
            password: MT5 password (optional, uses config if not provided)
            server: MT5 server name (optional, uses config if not provided)
        """
        self.account = account or (config.mt5.account if config else 0)
        self.password = password or (config.mt5.password if config else "")
        self.server = server or (config.mt5.server if config else "")
        self._connected = False
        self._last_connected: Optional[datetime] = None
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 5
        self._reconnect_delay = 5  # seconds

    @property
    def is_connected(self) -> bool:
        """Check if connected to MT5 terminal."""
        if not self._connected:
            return False
        # Verify connection is still alive
        terminal_info = mt5.terminal_info()
        return terminal_info is not None and terminal_info.connected

    def initialize(self) -> bool:
        """Initialize MT5 terminal connection.

        Returns:
            True if initialization successful, False otherwise.

        Raises:
            MT5ConnectorError: If initialization fails.
        """
        if not mt5.initialize():
            error = mt5.last_error()
            raise MT5ConnectorError(f"MT5 initialization failed: {error}")

        return True

    def login(self) -> bool:
        """Authenticate with MT5 broker account.

        Returns:
            True if login successful, False otherwise.

        Raises:
            MT5ConnectorError: If login fails.
        """
        if not self.account or not self.password:
            raise MT5ConnectorError("Account credentials not provided")

        # Attempt login
        authorized = mt5.login(
            login=self.account,
            password=self.password,
            server=self.server,
        )

        if not authorized:
            error = mt5.last_error()
            raise MT5ConnectorError(f"MT5 login failed: {error}")

        self._connected = True
        self._last_connected = datetime.now()
        self._reconnect_attempts = 0

        return True

    def connect(self) -> bool:
        """Initialize and login to MT5.

        Convenience method that combines initialize() and login().

        Returns:
            True if connection successful.

        Raises:
            MT5ConnectorError: If connection fails.
        """
        self.initialize()
        return self.login()

    def disconnect(self) -> None:
        """Disconnect from MT5 terminal."""
        mt5.shutdown()
        self._connected = False

    def reconnect(self) -> bool:
        """Attempt to reconnect to MT5.

        Implements exponential backoff for reconnection attempts.

        Returns:
            True if reconnection successful.

        Raises:
            MT5ConnectorError: If max reconnection attempts exceeded.
        """
        self._reconnect_attempts += 1

        if self._reconnect_attempts > self._max_reconnect_attempts:
            raise MT5ConnectorError(
                f"Max reconnection attempts ({self._max_reconnect_attempts}) exceeded"
            )

        # Calculate delay with exponential backoff
        delay = self._reconnect_delay * (2 ** (self._reconnect_attempts - 1))
        time.sleep(min(delay, 60))  # Cap at 60 seconds

        # Attempt reconnection
        try:
            self.disconnect()
            return self.connect()
        except MT5ConnectorError:
            return False

    def get_account_info(self) -> AccountInfo:
        """Get current account information.

        Returns:
            AccountInfo with current account state.

        Raises:
            MT5ConnectorError: If unable to retrieve account info.
        """
        if not self.is_connected:
            raise MT5ConnectorError("Not connected to MT5")

        info = mt5.account_info()
        if info is None:
            raise MT5ConnectorError("Failed to get account info")

        return AccountInfo(
            login=info.login,
            server=info.server,
            balance=info.balance,
            equity=info.equity,
            margin=info.margin,
            free_margin=info.margin_free,
            margin_level=info.margin_level if info.margin_level else 0.0,
            leverage=info.leverage,
            currency=info.currency,
            name=info.name,
            company=info.company,
        )

    def get_terminal_info(self) -> dict:
        """Get MT5 terminal information.

        Returns:
            Dictionary with terminal info.
        """
        info = mt5.terminal_info()
        if info is None:
            return {}

        return {
            "connected": info.connected,
            "dlls_allowed": info.dlls_allowed,
            "trade_allowed": info.trade_allowed,
            "tradeapi_disabled": info.tradeapi_disabled,
            "path": info.path,
            "data_path": info.data_path,
            "company": info.company,
            "name": info.name,
            "language": info.language,
            "build": info.build,
        }

    def check_trade_allowed(self) -> bool:
        """Check if trading is allowed on the terminal.

        Returns:
            True if trading is enabled.
        """
        terminal = mt5.terminal_info()
        if terminal is None:
            return False
        return terminal.trade_allowed and not terminal.tradeapi_disabled

    def ensure_connected(self) -> bool:
        """Ensure connection is active, reconnect if needed.

        Returns:
            True if connected (possibly after reconnection).

        Raises:
            MT5ConnectorError: If unable to establish connection.
        """
        if self.is_connected:
            return True

        return self.reconnect()

    def __enter__(self) -> "MT5Connector":
        """Context manager entry - connect to MT5."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit - disconnect from MT5."""
        self.disconnect()
