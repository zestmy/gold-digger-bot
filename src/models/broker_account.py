"""Broker account model - MT5 account information."""

from datetime import datetime
from decimal import Decimal
from typing import Optional, TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.models.daily_summary import DailySummary
    from src.models.trade import Trade


class BrokerAccount(Base):
    """MT5 broker account connection."""

    __tablename__ = "broker_accounts"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign key
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)

    # Account identification
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    broker_name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_number: Mapped[str] = mapped_column(String(255), nullable=False)  # Encrypted in Laravel
    server: Mapped[str] = mapped_column(String(255), nullable=False)

    # Account type
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Account details
    account_currency: Mapped[str] = mapped_column(String(10), default="USD")
    leverage: Mapped[int] = mapped_column(Integer, default=100)

    # Last known values (synced from MT5)
    last_balance: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    last_equity: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    trades: Mapped[list["Trade"]] = relationship("Trade", back_populates="broker_account")
    daily_summaries: Mapped[list["DailySummary"]] = relationship(
        "DailySummary", back_populates="broker_account"
    )

    def __repr__(self) -> str:
        account_type = "demo" if self.is_demo else "live"
        return f"<BrokerAccount(id={self.id}, label='{self.label}', {account_type})>"
