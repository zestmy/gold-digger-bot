"""Trade partial model - tracks partial position closes."""

from datetime import datetime
from decimal import Decimal
from typing import Optional, TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.trade import Trade


class TradePartial(Base):
    """Partial close record for progressive profit-taking."""

    __tablename__ = "trade_partials"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign key
    trade_id: Mapped[int] = mapped_column(Integer, ForeignKey("trades.id"), nullable=False)

    # Partial close details
    close_type: Mapped[str] = mapped_column(String(20), nullable=False)  # tp1, tp2, tp3, manual
    lot_size_closed: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    close_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)

    # P&L for this partial
    pnl_pips: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    pnl_money: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))

    # Timing
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    trade: Mapped["Trade"] = relationship("Trade", back_populates="partials")

    def __repr__(self) -> str:
        return (
            f"<TradePartial(id={self.id}, trade_id={self.trade_id}, "
            f"type={self.close_type}, lots={self.lot_size_closed})>"
        )
