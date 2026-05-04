"""Bot log model - structured logging to database."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class BotLog(Base):
    """Bot activity and event logging."""

    __tablename__ = "bot_logs"

    # Primary key
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Foreign key (optional - user context)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)

    # Log details
    level: Mapped[str] = mapped_column(
        Enum("debug", "info", "warning", "error", "trade", name="log_level"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # mt5, strategy, risk, etc.
    message: Mapped[str] = mapped_column(Text, nullable=False)

    # Context (optional)
    related_trade_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("trades.id"), nullable=True
    )
    context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON extra data

    # Timing
    logged_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self) -> str:
        return f"<BotLog(id={self.id}, [{self.level}] {self.category}: {self.message[:50]}...)>"
