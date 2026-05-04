"""Strategy model - trading strategy parameters."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.signal import Signal
    from src.models.trade import Trade


class Strategy(Base):
    """Trading strategy configuration."""

    __tablename__ = "strategies"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign key
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)

    # Strategy identification
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)

    # Timeframes
    timeframe_entry: Mapped[str] = mapped_column(String(10), nullable=False)
    timeframe_trend: Mapped[str] = mapped_column(String(10), nullable=False)

    # EMA parameters
    ema_fast: Mapped[int] = mapped_column(Integer, nullable=False)
    ema_slow: Mapped[int] = mapped_column(Integer, nullable=False)

    # Filters
    adx_threshold: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    atr_period: Mapped[int] = mapped_column(Integer, nullable=False)

    # Take profit levels (in pips)
    tp1_pips: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    tp1_close_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    tp2_pips: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    tp2_close_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    tp3_pips: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    tp3_close_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)

    # Stop loss
    sl_atr_multiplier: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)

    # Exit rules
    exit_on_reversal: Mapped[bool] = mapped_column(Boolean, default=True)
    max_holding_bars: Mapped[int] = mapped_column(Integer, nullable=True)

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    trades: Mapped[list["Trade"]] = relationship("Trade", back_populates="strategy")
    signals: Mapped[list["Signal"]] = relationship("Signal", back_populates="strategy")

    def __repr__(self) -> str:
        return f"<Strategy(id={self.id}, name='{self.name}', symbol={self.symbol})>"
