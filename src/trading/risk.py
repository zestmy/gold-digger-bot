"""Risk management for trading operations.

Handles position sizing, daily loss limits, and trade validation.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import func

from src.config import config
from src.database import session_scope
from src.models.bot_settings import BotSettings
from src.models.trade import Trade
from src.mt5.connector import MT5Connector
from src.mt5.market_data import MarketData
from src.trading.strategy import TradeSignal


@dataclass
class RiskCheckResult:
    """Result of risk validation checks."""

    passed: bool
    reason: str = ""
    adjusted_lot_size: Optional[float] = None


@dataclass
class PositionSize:
    """Calculated position size."""

    lot_size: float
    risk_amount: float
    sl_pips: float
    pip_value: float


class RiskManager:
    """Risk management and position sizing.

    Handles:
    - Position sizing based on account risk %
    - Daily loss limit checking
    - Maximum concurrent trades
    - Trade validation before execution
    """

    def __init__(
        self,
        user_id: Optional[int] = None,
        mt5_connector: Optional[MT5Connector] = None,
    ):
        """Initialize risk manager.

        Args:
            user_id: User ID for settings lookup
            mt5_connector: MT5 connector for account info
        """
        self.user_id = user_id or (config.bot.user_id if config else 1)
        self.mt5 = mt5_connector
        self.market_data = MarketData()
        self._settings_cache: Optional[BotSettings] = None
        self._settings_cache_time: Optional[datetime] = None

    def get_settings(self, refresh: bool = False) -> BotSettings:
        """Get bot settings for user.

        Args:
            refresh: Force refresh from database

        Returns:
            BotSettings model
        """
        # Cache settings for 60 seconds
        if (
            not refresh
            and self._settings_cache
            and self._settings_cache_time
            and (datetime.now() - self._settings_cache_time).seconds < 60
        ):
            return self._settings_cache

        with session_scope() as session:
            settings = (
                session.query(BotSettings)
                .filter(BotSettings.user_id == self.user_id)
                .first()
            )
            if settings:
                session.expunge(settings)
                self._settings_cache = settings
                self._settings_cache_time = datetime.now()
                return settings

        # Return defaults if no settings found
        return BotSettings(
            user_id=self.user_id,
            is_active=False,
            risk_percentage=Decimal("1.00"),
            max_daily_loss_percentage=Decimal("3.00"),
            max_concurrent_trades=3,
        )

    def calculate_position_size(
        self,
        signal: TradeSignal,
        account_balance: Optional[float] = None,
    ) -> PositionSize:
        """Calculate position size based on risk percentage.

        Position sizing formula:
        lot_size = (account_balance * risk_%) / (sl_pips * pip_value_per_lot)

        Args:
            signal: Trade signal with entry and SL prices
            account_balance: Account balance (optional, fetched from MT5)

        Returns:
            PositionSize with calculated lot size
        """
        settings = self.get_settings()

        # Get account balance
        if account_balance is None and self.mt5:
            try:
                account_info = self.mt5.get_account_info()
                account_balance = account_info.balance
            except Exception:
                account_balance = 10000.0  # Default for calculation

        account_balance = account_balance or 10000.0

        # Calculate SL distance in pips
        sl_distance = abs(signal.entry_price - signal.sl_price)
        sl_pips = sl_distance / 0.10  # For gold, 1 pip = 0.10

        # Get pip value per standard lot
        pip_value_per_lot = self.market_data.calculate_pip_value(signal.symbol, 1.0)

        # Calculate risk amount
        risk_percent = float(settings.risk_percentage) / 100.0
        risk_amount = account_balance * risk_percent

        # Calculate lot size
        if sl_pips > 0 and pip_value_per_lot > 0:
            lot_size = risk_amount / (sl_pips * pip_value_per_lot)
        else:
            lot_size = 0.01  # Minimum

        # Round to valid lot step (typically 0.01)
        lot_size = round(lot_size, 2)

        # Apply min/max constraints
        symbol_info = self.market_data.get_symbol_info(signal.symbol)
        lot_size = max(lot_size, symbol_info.volume_min)
        lot_size = min(lot_size, symbol_info.volume_max)

        return PositionSize(
            lot_size=lot_size,
            risk_amount=risk_amount,
            sl_pips=sl_pips,
            pip_value=pip_value_per_lot,
        )

    def get_daily_pnl(self, broker_account_id: Optional[int] = None) -> float:
        """Get today's P&L for user.

        Args:
            broker_account_id: Filter by broker account (optional)

        Returns:
            Today's net P&L in account currency
        """
        today = date.today()

        with session_scope() as session:
            query = (
                session.query(func.sum(Trade.net_pnl_money))
                .filter(Trade.user_id == self.user_id)
                .filter(func.date(Trade.closed_at) == today)
                .filter(Trade.status.in_(["fully_closed", "stopped_out"]))
            )

            if broker_account_id:
                query = query.filter(Trade.broker_account_id == broker_account_id)

            result = query.scalar()
            return float(result) if result else 0.0

    def get_open_trade_count(self, broker_account_id: Optional[int] = None) -> int:
        """Get count of currently open trades.

        Args:
            broker_account_id: Filter by broker account (optional)

        Returns:
            Number of open trades
        """
        with session_scope() as session:
            query = (
                session.query(func.count(Trade.id))
                .filter(Trade.user_id == self.user_id)
                .filter(Trade.status.in_(["pending", "open", "partially_closed"]))
            )

            if broker_account_id:
                query = query.filter(Trade.broker_account_id == broker_account_id)

            result = query.scalar()
            return int(result) if result else 0

    def check_daily_loss_limit(
        self,
        account_balance: float,
        broker_account_id: Optional[int] = None,
    ) -> RiskCheckResult:
        """Check if daily loss limit has been reached.

        Args:
            account_balance: Current account balance
            broker_account_id: Broker account ID

        Returns:
            RiskCheckResult indicating if trading is allowed
        """
        settings = self.get_settings()
        daily_pnl = self.get_daily_pnl(broker_account_id)

        # Calculate loss limit in currency
        max_loss_pct = float(settings.max_daily_loss_percentage) / 100.0
        max_loss_amount = account_balance * max_loss_pct

        # Check if we've hit the limit
        if daily_pnl < 0 and abs(daily_pnl) >= max_loss_amount:
            return RiskCheckResult(
                passed=False,
                reason=f"Daily loss limit reached: ${abs(daily_pnl):.2f} / ${max_loss_amount:.2f}",
            )

        return RiskCheckResult(passed=True)

    def check_max_concurrent_trades(
        self,
        broker_account_id: Optional[int] = None,
    ) -> RiskCheckResult:
        """Check if maximum concurrent trades limit reached.

        Args:
            broker_account_id: Broker account ID

        Returns:
            RiskCheckResult indicating if new trade is allowed
        """
        settings = self.get_settings()
        open_count = self.get_open_trade_count(broker_account_id)

        if open_count >= settings.max_concurrent_trades:
            return RiskCheckResult(
                passed=False,
                reason=f"Max concurrent trades reached: {open_count}/{settings.max_concurrent_trades}",
            )

        return RiskCheckResult(passed=True)

    def check_session_allowed(self) -> RiskCheckResult:
        """Check if current session is allowed for trading.

        Returns:
            RiskCheckResult indicating if session is allowed
        """
        settings = self.get_settings()
        allowed_sessions = settings.get_allowed_sessions()

        current_session = self.market_data.get_current_session()

        # Check if current session overlaps with allowed
        session_allowed = False
        for allowed in allowed_sessions:
            if allowed.lower() in current_session.lower():
                session_allowed = True
                break
            # Handle overlap sessions
            if current_session == "london_newyork" and allowed in ["london", "newyork"]:
                session_allowed = True
                break

        if not session_allowed:
            return RiskCheckResult(
                passed=False,
                reason=f"Current session '{current_session}' not in allowed: {allowed_sessions}",
            )

        return RiskCheckResult(passed=True)

    def check_bot_active(self) -> RiskCheckResult:
        """Check if bot is active for this user.

        Returns:
            RiskCheckResult indicating if bot is active
        """
        settings = self.get_settings()

        if not settings.is_active:
            return RiskCheckResult(
                passed=False,
                reason="Bot is not active",
            )

        return RiskCheckResult(passed=True)

    def validate_trade(
        self,
        signal: TradeSignal,
        account_balance: float,
        broker_account_id: int,
    ) -> RiskCheckResult:
        """Run all risk checks for a potential trade.

        Args:
            signal: Trade signal to validate
            account_balance: Current account balance
            broker_account_id: Broker account ID

        Returns:
            RiskCheckResult with overall validation result
        """
        # Check bot is active
        check = self.check_bot_active()
        if not check.passed:
            return check

        # Check daily loss limit
        check = self.check_daily_loss_limit(account_balance, broker_account_id)
        if not check.passed:
            return check

        # Check concurrent trades
        check = self.check_max_concurrent_trades(broker_account_id)
        if not check.passed:
            return check

        # Check session
        check = self.check_session_allowed()
        if not check.passed:
            return check

        # Calculate position size
        position = self.calculate_position_size(signal, account_balance)

        return RiskCheckResult(
            passed=True,
            adjusted_lot_size=position.lot_size,
        )
