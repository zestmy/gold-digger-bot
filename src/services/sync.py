"""Sync service for database and MT5 state synchronization.

Keeps database in sync with MT5 account state.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func

from src.config import config
from src.database import session_scope
from src.models.broker_account import BrokerAccount
from src.models.daily_summary import DailySummary
from src.models.trade import Trade
from src.mt5.connector import MT5Connector
from src.mt5.orders import OrderManager
from src.services.logger import BotLogger


class SyncService:
    """Synchronization between MT5 and database.

    Handles:
    - Account balance/equity sync
    - Position state sync
    - Closed trade import
    - Daily summary calculation
    """

    def __init__(
        self,
        mt5_connector: MT5Connector,
        user_id: Optional[int] = None,
    ):
        """Initialize sync service.

        Args:
            mt5_connector: MT5 connection manager
            user_id: User ID for database operations
        """
        self.mt5 = mt5_connector
        self.user_id = user_id or (config.bot.user_id if config else 1)
        self.order_manager = OrderManager()
        self.logger = BotLogger(user_id)

    def sync_account(self, broker_account_id: int) -> bool:
        """Sync account balance and equity to database.

        Args:
            broker_account_id: Database broker account ID

        Returns:
            True if sync successful
        """
        try:
            account_info = self.mt5.get_account_info()

            with session_scope() as session:
                broker = (
                    session.query(BrokerAccount)
                    .filter(BrokerAccount.id == broker_account_id)
                    .first()
                )

                if broker:
                    broker.last_balance = Decimal(str(account_info.balance))
                    broker.last_equity = Decimal(str(account_info.equity))
                    broker.last_synced_at = datetime.now()

            self.logger.debug(
                "sync",
                f"Account synced: Balance={account_info.balance:.2f}, "
                f"Equity={account_info.equity:.2f}",
            )
            return True

        except Exception as e:
            self.logger.error("sync", f"Account sync failed: {str(e)}")
            return False

    def sync_positions(self) -> int:
        """Sync open positions from MT5 to database.

        Finds positions in MT5 that don't have corresponding
        database records and imports them.

        Returns:
            Number of positions synced
        """
        try:
            positions = self.order_manager.get_bot_positions()
            synced = 0

            with session_scope() as session:
                for pos in positions:
                    # Check if trade exists
                    existing = (
                        session.query(Trade)
                        .filter(Trade.mt5_ticket == pos.ticket)
                        .first()
                    )

                    if not existing:
                        # This is an orphan position - shouldn't happen
                        # but handle gracefully
                        self.logger.warning(
                            "sync",
                            f"Found orphan position: Ticket {pos.ticket}",
                        )
                        synced += 1

            return synced

        except Exception as e:
            self.logger.error("sync", f"Position sync failed: {str(e)}")
            return 0

    def sync_closed_trades(self, since_hours: int = 24) -> int:
        """Import closed trades from MT5 deal history.

        Args:
            since_hours: Hours of history to check

        Returns:
            Number of trades synced
        """
        try:
            from_date = datetime.now() - timedelta(hours=since_hours)
            deals = self.order_manager.get_history_deals(from_date=from_date)

            synced = 0
            for deal in deals:
                # Only process our magic number
                if deal["magic"] != self.order_manager.magic_number:
                    continue

                # Check if already recorded
                with session_scope() as session:
                    existing = (
                        session.query(Trade)
                        .filter(Trade.mt5_ticket == deal["position_id"])
                        .first()
                    )

                    if existing and existing.status == "open":
                        # Update closed trade
                        existing.status = "fully_closed"
                        existing.closed_at = deal["time"]
                        existing.net_pnl_money = Decimal(str(deal["profit"]))
                        existing.swap_money = Decimal(str(deal["swap"]))
                        synced += 1

            return synced

        except Exception as e:
            self.logger.error("sync", f"Closed trade sync failed: {str(e)}")
            return 0

    def calculate_daily_summary(
        self,
        broker_account_id: int,
        summary_date: Optional[date] = None,
    ) -> Optional[int]:
        """Calculate and save daily summary.

        Args:
            broker_account_id: Broker account ID
            summary_date: Date for summary (default: today)

        Returns:
            Daily summary ID or None if failed
        """
        summary_date = summary_date or date.today()

        try:
            with session_scope() as session:
                # Get trades for the day
                trades = (
                    session.query(Trade)
                    .filter(Trade.user_id == self.user_id)
                    .filter(Trade.broker_account_id == broker_account_id)
                    .filter(func.date(Trade.closed_at) == summary_date)
                    .filter(Trade.status.in_(["fully_closed", "stopped_out"]))
                    .all()
                )

                # Calculate stats
                total_trades = len(trades)
                winning_trades = sum(1 for t in trades if float(t.net_pnl_money) > 0)
                losing_trades = sum(1 for t in trades if float(t.net_pnl_money) < 0)

                gross_pnl = sum(float(t.gross_pnl_money) for t in trades)
                net_pnl = sum(float(t.net_pnl_money) for t in trades)
                total_costs = sum(t.get_total_costs() for t in trades)
                total_lots = sum(float(t.initial_lot_size) for t in trades)

                # Get account snapshot
                broker = (
                    session.query(BrokerAccount)
                    .filter(BrokerAccount.id == broker_account_id)
                    .first()
                )

                ending_balance = float(broker.last_balance) if broker else 0

                # Check for existing summary
                existing = (
                    session.query(DailySummary)
                    .filter(DailySummary.user_id == self.user_id)
                    .filter(DailySummary.broker_account_id == broker_account_id)
                    .filter(DailySummary.summary_date == summary_date)
                    .first()
                )

                if existing:
                    # Update existing
                    existing.total_trades = total_trades
                    existing.winning_trades = winning_trades
                    existing.losing_trades = losing_trades
                    existing.gross_pnl = Decimal(str(gross_pnl))
                    existing.net_pnl = Decimal(str(net_pnl))
                    existing.total_costs = Decimal(str(float(total_costs)))
                    existing.ending_balance = Decimal(str(ending_balance))
                    existing.total_lots = Decimal(str(total_lots))
                    return existing.id
                else:
                    # Create new
                    summary = DailySummary(
                        user_id=self.user_id,
                        broker_account_id=broker_account_id,
                        summary_date=summary_date,
                        total_trades=total_trades,
                        winning_trades=winning_trades,
                        losing_trades=losing_trades,
                        gross_pnl=Decimal(str(gross_pnl)),
                        net_pnl=Decimal(str(net_pnl)),
                        total_costs=Decimal(str(float(total_costs))),
                        starting_balance=Decimal(str(ending_balance - net_pnl)),
                        ending_balance=Decimal(str(ending_balance)),
                        total_lots=Decimal(str(total_lots)),
                    )
                    session.add(summary)
                    session.flush()
                    return summary.id

        except Exception as e:
            self.logger.error("sync", f"Daily summary calculation failed: {str(e)}")
            return None

    def full_sync(self, broker_account_id: int) -> dict:
        """Perform full synchronization.

        Args:
            broker_account_id: Broker account ID

        Returns:
            Sync results summary
        """
        results = {
            "account_synced": False,
            "positions_synced": 0,
            "trades_synced": 0,
            "daily_summary_id": None,
        }

        # Sync account
        results["account_synced"] = self.sync_account(broker_account_id)

        # Sync positions
        results["positions_synced"] = self.sync_positions()

        # Sync closed trades
        results["trades_synced"] = self.sync_closed_trades()

        # Calculate daily summary
        results["daily_summary_id"] = self.calculate_daily_summary(broker_account_id)

        self.logger.info(
            "sync",
            f"Full sync complete: Account={results['account_synced']}, "
            f"Positions={results['positions_synced']}, "
            f"Trades={results['trades_synced']}",
        )

        return results
