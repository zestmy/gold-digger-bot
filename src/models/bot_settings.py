"""Bot settings model - trading bot configuration."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class BotSettings(Base):
    """Per-user trading bot configuration."""

    __tablename__ = "bot_settings"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign key
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)

    # Master control
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    # Risk management
    risk_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("1.00"))
    max_daily_loss_percentage: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("3.00")
    )
    max_concurrent_trades: Mapped[int] = mapped_column(Integer, default=3)

    # Trading filters
    allowed_sessions: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )  # JSON array: ["london", "newyork"]
    min_atr_threshold: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    news_filter_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # Features
    capture_screenshots: Mapped[bool] = mapped_column(Boolean, default=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def get_allowed_sessions(self) -> list[str]:
        """Parse allowed_sessions JSON string to list."""
        import json

        if not self.allowed_sessions:
            return ["london", "newyork"]  # Default sessions
        try:
            return json.loads(self.allowed_sessions)
        except json.JSONDecodeError:
            return ["london", "newyork"]

    def __repr__(self) -> str:
        status = "active" if self.is_active else "inactive"
        return f"<BotSettings(id={self.id}, user_id={self.user_id}, {status})>"
