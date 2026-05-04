"""Logging service for bot operations.

Logs to both console and database for dashboard visibility.
"""

import json
import logging
import sys
from datetime import datetime
from typing import Optional

from src.config import config
from src.database import session_scope
from src.models.bot_log import BotLog


# Configure console logger
def setup_console_logger(level: str = "INFO") -> logging.Logger:
    """Set up console logger.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)

    Returns:
        Configured logger
    """
    logger = logging.getLogger("gold_digger")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


# Global console logger
console_logger = setup_console_logger(config.bot.log_level if config else "INFO")


class BotLogger:
    """Logger that writes to both console and database.

    Log levels:
    - DEBUG: Detailed debugging info (console only)
    - INFO: General operational messages
    - WARNING: Potential issues
    - ERROR: Error conditions
    - TRADE: Trade-specific events (always logged to DB)
    """

    def __init__(self, user_id: Optional[int] = None):
        """Initialize logger.

        Args:
            user_id: User ID for database logs
        """
        self.user_id = user_id or (config.bot.user_id if config else 1)
        self.console = console_logger

    def _log_to_db(
        self,
        level: str,
        category: str,
        message: str,
        trade_id: Optional[int] = None,
        context: Optional[dict] = None,
    ) -> None:
        """Write log entry to database.

        Args:
            level: Log level
            category: Log category (mt5, strategy, risk, trade, etc.)
            message: Log message
            trade_id: Related trade ID (optional)
            context: Additional context data (optional)
        """
        try:
            with session_scope() as session:
                log = BotLog(
                    user_id=self.user_id,
                    level=level.lower(),
                    category=category,
                    message=message[:1000],  # Truncate long messages
                    related_trade_id=trade_id,
                    context=json.dumps(context) if context else None,
                    logged_at=datetime.now(),
                )
                session.add(log)
        except Exception as e:
            # Don't let logging errors crash the bot
            self.console.error(f"Failed to write log to DB: {e}")

    def debug(self, category: str, message: str, **context) -> None:
        """Log debug message (console only).

        Args:
            category: Log category
            message: Log message
            **context: Additional context
        """
        self.console.debug(f"[{category}] {message}")

    def info(
        self,
        category: str,
        message: str,
        trade_id: Optional[int] = None,
        **context,
    ) -> None:
        """Log info message.

        Args:
            category: Log category
            message: Log message
            trade_id: Related trade ID
            **context: Additional context
        """
        self.console.info(f"[{category}] {message}")
        self._log_to_db("info", category, message, trade_id, context if context else None)

    def warning(
        self,
        category: str,
        message: str,
        trade_id: Optional[int] = None,
        **context,
    ) -> None:
        """Log warning message.

        Args:
            category: Log category
            message: Log message
            trade_id: Related trade ID
            **context: Additional context
        """
        self.console.warning(f"[{category}] {message}")
        self._log_to_db("warning", category, message, trade_id, context if context else None)

    def error(
        self,
        category: str,
        message: str,
        trade_id: Optional[int] = None,
        **context,
    ) -> None:
        """Log error message.

        Args:
            category: Log category
            message: Log message
            trade_id: Related trade ID
            **context: Additional context
        """
        self.console.error(f"[{category}] {message}")
        self._log_to_db("error", category, message, trade_id, context if context else None)

    def trade(
        self,
        message: str,
        trade_id: Optional[int] = None,
        **context,
    ) -> None:
        """Log trade-specific event.

        Trade events are always logged to database for audit trail.

        Args:
            message: Trade event message
            trade_id: Related trade ID
            **context: Additional context
        """
        self.console.info(f"[TRADE] {message}")
        self._log_to_db("trade", "trade", message, trade_id, context if context else None)

    def startup(self) -> None:
        """Log bot startup."""
        self.info("system", "Gold Digger Bot starting up...")

    def shutdown(self) -> None:
        """Log bot shutdown."""
        self.info("system", "Gold Digger Bot shutting down...")

    def mt5_connected(self, account: int, server: str) -> None:
        """Log MT5 connection.

        Args:
            account: MT5 account number
            server: MT5 server
        """
        self.info(
            "mt5",
            f"Connected to MT5: Account {account} on {server}",
            account=account,
            server=server,
        )

    def mt5_disconnected(self) -> None:
        """Log MT5 disconnection."""
        self.warning("mt5", "Disconnected from MT5")

    def signal_generated(
        self,
        strategy_name: str,
        direction: str,
        symbol: str,
        confidence: float,
    ) -> None:
        """Log signal generation.

        Args:
            strategy_name: Strategy that generated signal
            direction: Signal direction
            symbol: Trading symbol
            confidence: Signal confidence score
        """
        self.info(
            "strategy",
            f"Signal: {direction.upper()} {symbol} (Strategy: {strategy_name}, "
            f"Confidence: {confidence:.2%})",
            strategy=strategy_name,
            direction=direction,
            symbol=symbol,
            confidence=confidence,
        )
