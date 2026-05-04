"""Daily summary model - aggregated daily performance stats."""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.broker_account import BrokerAccount


class DailySummary(Base):
    """Pre-aggregated daily trading statistics."""

    __tablename__ = "daily_summaries"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign keys
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    broker_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("broker_accounts.id"), nullable=False
    )

    # Date
    summary_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Trade counts
    total_trades: Mapped[int] = mapped_column(Integer, default=0)
    winning_trades: Mapped[int] = mapped_column(Integer, default=0)
    losing_trades: Mapped[int] = mapped_column(Integer, default=0)

    # P&L
    gross_pnl: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    net_pnl: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    total_costs: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))

    # Account snapshot
    starting_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    ending_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    max_drawdown: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    max_drawdown_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))

    # Volume
    total_lots: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0"))

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    broker_account: Mapped["BrokerAccount"] = relationship(
        "BrokerAccount", back_populates="daily_summaries"
    )

    @property
    def win_rate(self) -> float:
        """Calculate win rate percentage."""
        if self.total_trades == 0:
            return 0.0
        return (self.winning_trades / self.total_trades) * 100

    def __repr__(self) -> str:
        return (
            f"<DailySummary(id={self.id}, date={self.summary_date}, "
            f"trades={self.total_trades}, pnl={self.net_pnl})>"
        )
