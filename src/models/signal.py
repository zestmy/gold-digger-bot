"""Signal model - records all generated trade signals."""

from datetime import datetime
from decimal import Decimal
from typing import Optional, TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.strategy import Strategy


class Signal(Base):
    """Trade signal record - includes both executed and skipped signals."""

    __tablename__ = "signals"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign keys
    strategy_id: Mapped[int] = mapped_column(Integer, ForeignKey("strategies.id"), nullable=False)
    resulting_trade_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("trades.id"), nullable=True
    )

    # Signal details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    direction: Mapped[str] = mapped_column(
        Enum("buy", "sell", name="signal_direction"), nullable=False
    )

    # Price levels
    entry_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    sl_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp1_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp2_price: Mapped[Decimal] = mapped_column(Numeric(12, 5), nullable=False)
    tp3_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 5), nullable=True)

    # Position sizing
    suggested_lot_size: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)

    # Confidence score (0-1)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)

    # Features JSON - indicator values at signal time
    features: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Execution status
    was_executed: Mapped[bool] = mapped_column(Boolean, default=False)
    skip_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Timing
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    strategy: Mapped["Strategy"] = relationship("Strategy", back_populates="signals")

    def __repr__(self) -> str:
        executed = "executed" if self.was_executed else "skipped"
        return (
            f"<Signal(id={self.id}, {self.direction} {self.symbol} "
            f"@ {self.entry_price}, {executed})>"
        )
