"""Trade model - core trading entity."""

from datetime import datetime
from decimal import Decimal
from typing import Optional, TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.broker_account import BrokerAccount
    from src.models.strategy import Strategy
    from src.models.trade_partial import TradePartial


class Trade(Base):
    """Trade model representing a complete trade lifecycle."""

    __tablename__ = "trades"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign keys
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    strategy_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategies.id"), nullable=False)
    broker_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("broker_accounts.id"), nullable=False
    )

    # MT5 identification
    mt5_ticket: Mapped[Optional[int]] = mapped_column(BigInteger, unique=True, nullable=True)
    magic_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Trade details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    direction: Mapped[str] = mapped_column(
        Enum("buy", "sell", name="trade_direction"), nullable=False
    )
    initial_lot_size: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    remaining_lot_size: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)

    # Price levels (5 decimal places for gold)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    sl_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp1_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp2_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp3_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 5), nullable=True)

    # Cost tracking
    entry_spread_pips: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    entry_spread_money: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4), nullable=True)
    commission_money: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0"))
    swap_money: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0"))
    slippage_pips: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)

    # P&L tracking
    gross_pnl_pips: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    gross_pnl_money: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    net_pnl_money: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))

    # Status and metadata
    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "open",
            "partially_closed",
            "fully_closed",
            "stopped_out",
            "cancelled",
            name="trade_status",
        ),
        default="pending",
    )
    closure_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    strategy: Mapped["Strategy"] = relationship("Strategy", back_populates="trades")
    broker_account: Mapped["BrokerAccount"] = relationship("BrokerAccount", back_populates="trades")
    partials: Mapped[list["TradePartial"]] = relationship("TradePartial", back_populates="trade")

    def is_open(self) -> bool:
        """Check if trade is still open."""
        return self.status in ("pending", "open", "partially_closed")

    def get_total_costs(self) -> Decimal:
        """Calculate total trading costs."""
        spread = self.entry_spread_money or Decimal("0")
        commission = self.commission_money or Decimal("0")
        swap = self.swap_money or Decimal("0")
        return spread + commission + swap

    def __repr__(self) -> str:
        return (
            f"<Trade(id={self.id}, ticket={self.mt5_ticket}, "
            f"{self.direction} {self.symbol} @ {self.entry_price}, status={self.status})>"
        )
