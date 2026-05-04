"""Trade execution module.

Handles the full lifecycle of trade execution from signal to position.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

from src.config import config
from src.database import session_scope
from src.models.trade import Trade
from src.models.trade_partial import TradePartial
from src.models.strategy import Strategy
from src.mt5.connector import MT5Connector
from src.mt5.market_data import MarketData
from src.mt5.orders import OrderManager, OrderResult, Position
from src.services.logger import BotLogger
from src.trading.risk import RiskManager
from src.trading.strategy import TradeSignal, StrategyEngine


@dataclass
class ExecutionResult:
    """Result of trade execution."""

    success: bool
    trade_id: Optional[int] = None
    mt5_ticket: Optional[int] = None
    error: str = ""


class TradeExecutor:
    """Trade execution and position management.

    Handles:
    - Signal validation and execution
    - Position monitoring for TP/SL hits
    - Partial close management
    - Trade record synchronization
    """

    def __init__(
        self,
        mt5_connector: MT5Connector,
        user_id: Optional[int] = None,
    ):
        """Initialize trade executor.

        Args:
            mt5_connector: MT5 connection manager
            user_id: User ID for database operations
        """
        self.mt5 = mt5_connector
        self.user_id = user_id or (config.bot.user_id if config else 1)
        self.order_manager = OrderManager()
        self.market_data = MarketData()
        self.risk_manager = RiskManager(user_id, mt5_connector)
        self.strategy_engine = StrategyEngine(user_id)
        self.logger = BotLogger(user_id)

    def execute_signal(
        self,
        signal: TradeSignal,
        broker_account_id: int,
    ) -> ExecutionResult:
        """Execute a trade signal.

        Args:
            signal: Trade signal to execute
            broker_account_id: Broker account for execution

        Returns:
            ExecutionResult with execution details
        """
        try:
            # Get account info
            account_info = self.mt5.get_account_info()

            # Validate trade with risk checks
            risk_check = self.risk_manager.validate_trade(
                signal, account_info.balance, broker_account_id
            )

            if not risk_check.passed:
                # Save skipped signal
                self.strategy_engine.save_signal(
                    signal, was_executed=False, skip_reason=risk_check.reason
                )
                self.logger.warning(
                    "trade",
                    f"Signal skipped: {risk_check.reason}",
                )
                return ExecutionResult(success=False, error=risk_check.reason)

            # Use adjusted lot size from risk manager
            lot_size = risk_check.adjusted_lot_size or 0.01

            # Get current spread
            tick = self.market_data.get_tick(signal.symbol)
            spread_pips = self.market_data.get_spread_pips(signal.symbol)
            spread_money = spread_pips * self.market_data.calculate_pip_value(
                signal.symbol, lot_size
            )

            # Place the order
            order_result = self.order_manager.place_market_order(
                symbol=signal.symbol,
                direction=signal.direction,
                lot_size=lot_size,
                sl_price=signal.sl_price,
                tp_price=signal.tp1_price,  # Set TP1 as initial TP
                comment=f"GD S{signal.strategy_id}",
            )

            if not order_result.success:
                self.strategy_engine.save_signal(
                    signal, was_executed=False, skip_reason=order_result.error_message
                )
                self.logger.error(
                    "trade",
                    f"Order failed: {order_result.error_message}",
                )
                return ExecutionResult(success=False, error=order_result.error_message)

            # Create trade record in database
            trade_id = self._create_trade_record(
                signal=signal,
                broker_account_id=broker_account_id,
                mt5_ticket=order_result.ticket,
                lot_size=lot_size,
                fill_price=order_result.price,
                spread_pips=spread_pips,
                spread_money=spread_money,
            )

            # Save executed signal
            self.strategy_engine.save_signal(
                signal, was_executed=True, resulting_trade_id=trade_id
            )

            self.logger.trade(
                f"Trade opened: {signal.direction.upper()} {lot_size} {signal.symbol} "
                f"@ {order_result.price}, SL: {signal.sl_price}, TP1: {signal.tp1_price}",
                trade_id=trade_id,
            )

            return ExecutionResult(
                success=True,
                trade_id=trade_id,
                mt5_ticket=order_result.ticket,
            )

        except Exception as e:
            self.logger.error("trade", f"Execution error: {str(e)}")
            return ExecutionResult(success=False, error=str(e))

    def _create_trade_record(
        self,
        signal: TradeSignal,
        broker_account_id: int,
        mt5_ticket: int,
        lot_size: float,
        fill_price: float,
        spread_pips: float,
        spread_money: float,
    ) -> int:
        """Create trade record in database.

        Args:
            signal: Original trade signal
            broker_account_id: Broker account ID
            mt5_ticket: MT5 position ticket
            lot_size: Executed lot size
            fill_price: Actual fill price
            spread_pips: Spread at entry
            spread_money: Spread cost

        Returns:
            Trade ID
        """
        with session_scope() as session:
            trade = Trade(
                user_id=self.user_id,
                strategy_id=signal.strategy_id,
                broker_account_id=broker_account_id,
                mt5_ticket=mt5_ticket,
                magic_number=self.order_manager.magic_number,
                symbol=signal.symbol,
                direction=signal.direction,
                initial_lot_size=Decimal(str(lot_size)),
                remaining_lot_size=Decimal(str(lot_size)),
                entry_price=Decimal(str(fill_price)),
                sl_price=Decimal(str(signal.sl_price)),
                tp1_price=Decimal(str(signal.tp1_price)),
                tp2_price=Decimal(str(signal.tp2_price)),
                tp3_price=Decimal(str(signal.tp3_price)) if signal.tp3_price else None,
                entry_spread_pips=Decimal(str(spread_pips)),
                entry_spread_money=Decimal(str(spread_money)),
                status="open",
                opened_at=datetime.now(),
            )
            session.add(trade)
            session.flush()
            trade_id = trade.id

        return trade_id

    def check_partial_close(self, trade: Trade, position: Position) -> Optional[str]:
        """Check if a partial close should be executed.

        Args:
            trade: Database trade record
            position: Current MT5 position

        Returns:
            Partial close type ('tp1', 'tp2', 'tp3') or None
        """
        current_price = position.price_current
        direction = trade.direction
        remaining = float(trade.remaining_lot_size)

        # Get strategy for close percentages
        with session_scope() as session:
            strategy = session.query(Strategy).filter(Strategy.id == trade.strategy_id).first()
            if not strategy:
                return None

            tp1_close_pct = float(strategy.tp1_close_pct) / 100.0
            tp2_close_pct = float(strategy.tp2_close_pct) / 100.0

        # Check TP levels based on direction
        if direction == "buy":
            # TP1 check
            if (
                current_price >= float(trade.tp1_price)
                and remaining >= float(trade.initial_lot_size) * 0.9
            ):
                return "tp1"
            # TP2 check
            elif (
                current_price >= float(trade.tp2_price)
                and remaining < float(trade.initial_lot_size) * 0.9
                and remaining > float(trade.initial_lot_size) * 0.4
            ):
                return "tp2"
            # TP3 handled by MT5 TP
        else:  # sell
            if (
                current_price <= float(trade.tp1_price)
                and remaining >= float(trade.initial_lot_size) * 0.9
            ):
                return "tp1"
            elif (
                current_price <= float(trade.tp2_price)
                and remaining < float(trade.initial_lot_size) * 0.9
                and remaining > float(trade.initial_lot_size) * 0.4
            ):
                return "tp2"

        return None

    def execute_partial_close(
        self,
        trade: Trade,
        position: Position,
        close_type: str,
    ) -> bool:
        """Execute a partial close for take profit.

        Args:
            trade: Database trade record
            position: MT5 position
            close_type: Type of close ('tp1', 'tp2')

        Returns:
            True if partial close successful
        """
        try:
            # Get strategy for close percentages
            with session_scope() as session:
                strategy = session.query(Strategy).filter(Strategy.id == trade.strategy_id).first()
                if not strategy:
                    return False

                if close_type == "tp1":
                    close_pct = float(strategy.tp1_close_pct) / 100.0
                elif close_type == "tp2":
                    close_pct = float(strategy.tp2_close_pct) / 100.0
                else:
                    return False

            # Calculate lots to close
            lots_to_close = round(float(trade.initial_lot_size) * close_pct, 2)
            lots_to_close = min(lots_to_close, float(trade.remaining_lot_size))

            if lots_to_close < 0.01:
                return False

            # Execute partial close
            result = self.order_manager.close_position(
                ticket=position.ticket,
                lot_size=lots_to_close,
                comment=f"GD {close_type.upper()}",
            )

            if not result.success:
                self.logger.error(
                    "trade",
                    f"Partial close failed: {result.error_message}",
                    trade_id=trade.id,
                )
                return False

            # Calculate P&L for this partial
            pnl_pips = self._calculate_pnl_pips(
                trade.direction,
                float(trade.entry_price),
                result.price,
            )
            pip_value = self.market_data.calculate_pip_value(trade.symbol, lots_to_close)
            pnl_money = pnl_pips * pip_value

            # Record partial close
            self._record_partial_close(
                trade_id=trade.id,
                close_type=close_type,
                lot_size=lots_to_close,
                close_price=result.price,
                pnl_pips=pnl_pips,
                pnl_money=pnl_money,
            )

            # Update trade record
            self._update_trade_after_partial(
                trade_id=trade.id,
                lots_closed=lots_to_close,
            )

            # Update TP to next level
            if close_type == "tp1":
                self.order_manager.modify_position(
                    ticket=position.ticket,
                    tp_price=float(trade.tp2_price),
                )
            elif close_type == "tp2" and trade.tp3_price:
                self.order_manager.modify_position(
                    ticket=position.ticket,
                    tp_price=float(trade.tp3_price),
                )

            self.logger.trade(
                f"Partial close ({close_type}): {lots_to_close} lots @ {result.price}, "
                f"P&L: {pnl_money:.2f}",
                trade_id=trade.id,
            )

            return True

        except Exception as e:
            self.logger.error("trade", f"Partial close error: {str(e)}", trade_id=trade.id)
            return False

    def _calculate_pnl_pips(
        self,
        direction: str,
        entry_price: float,
        exit_price: float,
    ) -> float:
        """Calculate P&L in pips.

        Args:
            direction: Trade direction
            entry_price: Entry price
            exit_price: Exit price

        Returns:
            P&L in pips
        """
        if direction == "buy":
            return (exit_price - entry_price) / 0.10  # Gold pip = 0.10
        else:
            return (entry_price - exit_price) / 0.10

    def _record_partial_close(
        self,
        trade_id: int,
        close_type: str,
        lot_size: float,
        close_price: float,
        pnl_pips: float,
        pnl_money: float,
    ) -> None:
        """Record partial close in database.

        Args:
            trade_id: Trade ID
            close_type: Type of close
            lot_size: Lots closed
            close_price: Close price
            pnl_pips: P&L in pips
            pnl_money: P&L in money
        """
        with session_scope() as session:
            partial = TradePartial(
                trade_id=trade_id,
                close_type=close_type,
                lot_size_closed=Decimal(str(lot_size)),
                close_price=Decimal(str(close_price)),
                pnl_pips=Decimal(str(pnl_pips)),
                pnl_money=Decimal(str(pnl_money)),
                closed_at=datetime.now(),
            )
            session.add(partial)

    def _update_trade_after_partial(
        self,
        trade_id: int,
        lots_closed: float,
    ) -> None:
        """Update trade record after partial close.

        Args:
            trade_id: Trade ID
            lots_closed: Lots that were closed
        """
        with session_scope() as session:
            trade = session.query(Trade).filter(Trade.id == trade_id).first()
            if trade:
                new_remaining = float(trade.remaining_lot_size) - lots_closed
                trade.remaining_lot_size = Decimal(str(max(new_remaining, 0)))
                trade.status = "partially_closed"

    def close_trade(
        self,
        trade: Trade,
        reason: str = "manual",
    ) -> bool:
        """Fully close a trade.

        Args:
            trade: Trade to close
            reason: Closure reason

        Returns:
            True if close successful
        """
        try:
            result = self.order_manager.close_position(
                ticket=trade.mt5_ticket,
                comment=f"GD {reason}",
            )

            if not result.success:
                self.logger.error(
                    "trade",
                    f"Close failed: {result.error_message}",
                    trade_id=trade.id,
                )
                return False

            # Calculate final P&L
            pnl_pips = self._calculate_pnl_pips(
                trade.direction,
                float(trade.entry_price),
                result.price,
            )
            pip_value = self.market_data.calculate_pip_value(
                trade.symbol, float(trade.remaining_lot_size)
            )
            pnl_money = pnl_pips * pip_value

            # Update trade record
            self._finalize_trade(
                trade_id=trade.id,
                close_price=result.price,
                pnl_pips=pnl_pips,
                pnl_money=pnl_money,
                reason=reason,
            )

            self.logger.trade(
                f"Trade closed ({reason}): @ {result.price}, P&L: {pnl_money:.2f}",
                trade_id=trade.id,
            )

            return True

        except Exception as e:
            self.logger.error("trade", f"Close error: {str(e)}", trade_id=trade.id)
            return False

    def _finalize_trade(
        self,
        trade_id: int,
        close_price: float,
        pnl_pips: float,
        pnl_money: float,
        reason: str,
    ) -> None:
        """Finalize trade record after full close.

        Args:
            trade_id: Trade ID
            close_price: Final close price
            pnl_pips: Total P&L in pips
            pnl_money: Total P&L in money
            reason: Closure reason
        """
        with session_scope() as session:
            trade = session.query(Trade).filter(Trade.id == trade_id).first()
            if trade:
                # Get existing partials P&L
                existing_pnl = sum(float(p.pnl_money) for p in trade.partials)

                trade.remaining_lot_size = Decimal("0")
                trade.gross_pnl_pips = Decimal(str(pnl_pips))
                trade.gross_pnl_money = Decimal(str(pnl_money + existing_pnl))
                trade.net_pnl_money = trade.gross_pnl_money - trade.entry_spread_money
                trade.status = "stopped_out" if reason == "sl" else "fully_closed"
                trade.closure_reason = reason
                trade.closed_at = datetime.now()

    def monitor_positions(self) -> None:
        """Monitor all open positions for TP hits and manage partials."""
        # Get open trades from database
        with session_scope() as session:
            open_trades = (
                session.query(Trade)
                .filter(Trade.user_id == self.user_id)
                .filter(Trade.status.in_(["open", "partially_closed"]))
                .all()
            )

            for trade in open_trades:
                # Get MT5 position
                position = self.order_manager.get_position_by_ticket(trade.mt5_ticket)

                if position is None:
                    # Position was closed (SL or manual)
                    self._handle_closed_position(trade)
                    continue

                # Check for partial close opportunity
                close_type = self.check_partial_close(trade, position)
                if close_type:
                    self.execute_partial_close(trade, position, close_type)

    def _handle_closed_position(self, trade: Trade) -> None:
        """Handle a position that was closed externally (SL hit or manual).

        Args:
            trade: Trade record for closed position
        """
        # Get deal history for this position
        from datetime import timedelta

        deals = self.order_manager.get_history_deals(
            from_date=trade.opened_at - timedelta(hours=1),
            symbol=trade.symbol,
        )

        # Find the closing deal
        close_deal = None
        for deal in deals:
            if deal.get("position_id") == trade.mt5_ticket:
                close_deal = deal
                break

        if close_deal:
            self._finalize_trade(
                trade_id=trade.id,
                close_price=close_deal["price"],
                pnl_pips=self._calculate_pnl_pips(
                    trade.direction,
                    float(trade.entry_price),
                    close_deal["price"],
                ),
                pnl_money=close_deal["profit"],
                reason="sl" if close_deal["profit"] < 0 else "tp",
            )
        else:
            # Mark as closed without details
            with session_scope() as session:
                db_trade = session.query(Trade).filter(Trade.id == trade.id).first()
                if db_trade:
                    db_trade.status = "fully_closed"
                    db_trade.closure_reason = "external"
                    db_trade.closed_at = datetime.now()
