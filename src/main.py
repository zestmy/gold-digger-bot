"""Main entry point for Gold Digger Trading Bot.

Implements the main trading loop and coordinates all components.
"""

import signal
import sys
import time
from datetime import datetime, timedelta
from typing import Optional

import schedule

from src.config import config
from src.database import session_scope
from src.models.bot_settings import BotSettings
from src.models.broker_account import BrokerAccount
from src.mt5.connector import MT5Connector, MT5ConnectorError
from src.services.logger import BotLogger
from src.services.sync import SyncService
from src.trading.execution import TradeExecutor
from src.trading.strategy import StrategyEngine


class GoldDiggerBot:
    """Main trading bot controller.

    Coordinates:
    - MT5 connection management
    - Strategy signal scanning
    - Trade execution
    - Position monitoring
    - Data synchronization
    """

    def __init__(self, demo_mode: bool = False):
        """Initialize the bot.

        Args:
            demo_mode: If True, don't execute real trades
        """
        self.demo_mode = demo_mode or (config.bot.demo_mode if config else False)
        self.user_id = config.bot.user_id if config else 1
        self.running = False
        self.logger = BotLogger(self.user_id)

        # Components (initialized on start)
        self.mt5: Optional[MT5Connector] = None
        self.strategy_engine: Optional[StrategyEngine] = None
        self.trade_executor: Optional[TradeExecutor] = None
        self.sync_service: Optional[SyncService] = None

        # State
        self.broker_account_id: Optional[int] = None
        self.last_signal_scan: Optional[datetime] = None
        self.last_sync: Optional[datetime] = None

    def _get_active_broker_account(self) -> Optional[BrokerAccount]:
        """Get the active broker account for this user.

        Returns:
            Active BrokerAccount or None
        """
        with session_scope() as session:
            account = (
                session.query(BrokerAccount)
                .filter(BrokerAccount.user_id == self.user_id)
                .filter(BrokerAccount.is_active == True)
                .first()
            )
            if account:
                session.expunge(account)
            return account

    def _is_bot_active(self) -> bool:
        """Check if bot is active in settings.

        Returns:
            True if bot should be trading
        """
        with session_scope() as session:
            settings = (
                session.query(BotSettings)
                .filter(BotSettings.user_id == self.user_id)
                .first()
            )
            return settings.is_active if settings else False

    def start(self) -> None:
        """Start the trading bot."""
        self.logger.startup()

        # Get broker account
        broker_account = self._get_active_broker_account()
        if not broker_account:
            self.logger.error("startup", "No active broker account found")
            return

        self.broker_account_id = broker_account.id

        # Initialize MT5 connection
        try:
            self.mt5 = MT5Connector()
            self.mt5.connect()
            account_info = self.mt5.get_account_info()
            self.logger.mt5_connected(account_info.login, account_info.server)
        except MT5ConnectorError as e:
            self.logger.error("startup", f"MT5 connection failed: {e}")
            return

        # Verify trading is allowed
        if not self.mt5.check_trade_allowed():
            self.logger.error("startup", "Trading is not allowed in MT5 terminal")
            return

        # Initialize components
        self.strategy_engine = StrategyEngine(self.user_id)
        self.trade_executor = TradeExecutor(self.mt5, self.user_id)
        self.sync_service = SyncService(self.mt5, self.user_id)

        # Initial sync
        self.sync_service.sync_account(self.broker_account_id)

        # Set up scheduled tasks
        self._setup_schedules()

        # Start main loop
        self.running = True
        self.logger.info("startup", "Bot started successfully")

        if self.demo_mode:
            self.logger.warning("startup", "Running in DEMO MODE - no real trades")

        self._main_loop()

    def stop(self) -> None:
        """Stop the trading bot."""
        self.logger.shutdown()
        self.running = False

        if self.mt5:
            self.mt5.disconnect()
            self.logger.mt5_disconnected()

    def _setup_schedules(self) -> None:
        """Set up scheduled tasks."""
        # Sync account every minute
        schedule.every(1).minutes.do(self._scheduled_sync)

        # Calculate daily summary at end of day
        schedule.every().day.at("23:55").do(self._scheduled_daily_summary)

    def _scheduled_sync(self) -> None:
        """Scheduled sync task."""
        if self.sync_service and self.broker_account_id:
            self.sync_service.sync_account(self.broker_account_id)
            self.last_sync = datetime.now()

    def _scheduled_daily_summary(self) -> None:
        """Scheduled daily summary calculation."""
        if self.sync_service and self.broker_account_id:
            self.sync_service.calculate_daily_summary(self.broker_account_id)
            self.logger.info("sync", "Daily summary calculated")

    def _main_loop(self) -> None:
        """Main trading loop."""
        # Signal scan interval (seconds)
        scan_interval = 60  # Check for signals every minute

        while self.running:
            try:
                # Run scheduled tasks
                schedule.run_pending()

                # Check if bot is still active
                if not self._is_bot_active():
                    self.logger.debug("main", "Bot is inactive, skipping cycle")
                    time.sleep(5)
                    continue

                # Ensure MT5 connection
                if not self.mt5.is_connected:
                    self.logger.warning("main", "MT5 disconnected, reconnecting...")
                    try:
                        self.mt5.reconnect()
                        self.logger.mt5_connected(
                            self.mt5.account, self.mt5.server
                        )
                    except MT5ConnectorError:
                        self.logger.error("main", "Reconnection failed, waiting...")
                        time.sleep(30)
                        continue

                # Signal scanning
                now = datetime.now()
                if (
                    self.last_signal_scan is None
                    or (now - self.last_signal_scan).seconds >= scan_interval
                ):
                    self._scan_and_execute()
                    self.last_signal_scan = now

                # Position monitoring
                self._monitor_positions()

                # Small sleep to prevent CPU hammering
                time.sleep(1)

            except KeyboardInterrupt:
                self.logger.info("main", "Shutdown requested")
                break
            except Exception as e:
                self.logger.error("main", f"Error in main loop: {str(e)}")
                time.sleep(5)

        self.stop()

    def _scan_and_execute(self) -> None:
        """Scan for signals and execute trades."""
        if not self.strategy_engine or not self.trade_executor:
            return

        # Scan all strategies
        signals = self.strategy_engine.scan_all_strategies()

        for signal in signals:
            self.logger.signal_generated(
                strategy_name=f"Strategy {signal.strategy_id}",
                direction=signal.direction,
                symbol=signal.symbol,
                confidence=signal.confidence_score,
            )

            if self.demo_mode:
                self.logger.info(
                    "demo",
                    f"[DEMO] Would execute: {signal.direction.upper()} "
                    f"{signal.symbol} @ {signal.entry_price}",
                )
                # Save signal as not executed
                self.strategy_engine.save_signal(
                    signal, was_executed=False, skip_reason="Demo mode"
                )
            else:
                # Execute the trade
                result = self.trade_executor.execute_signal(
                    signal, self.broker_account_id
                )
                if not result.success:
                    self.logger.warning(
                        "execution",
                        f"Signal execution failed: {result.error}",
                    )

    def _monitor_positions(self) -> None:
        """Monitor and manage open positions."""
        if not self.trade_executor:
            return

        try:
            self.trade_executor.monitor_positions()
        except Exception as e:
            self.logger.error("monitor", f"Position monitoring error: {str(e)}")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Gold Digger Trading Bot")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run in demo mode (no real trades)",
    )
    args = parser.parse_args()

    # Handle graceful shutdown
    bot = GoldDiggerBot(demo_mode=args.demo)

    def signal_handler(sig, frame):
        print("\nShutdown signal received...")
        bot.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start the bot
    bot.start()


if __name__ == "__main__":
    main()
