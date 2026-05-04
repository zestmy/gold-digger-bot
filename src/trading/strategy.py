"""Strategy engine for signal generation.

Implements EMA crossover with ADX filter strategy for XAUUSD.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

import pandas as pd

from src.config import config
from src.database import session_scope
from src.models.signal import Signal as SignalModel
from src.models.strategy import Strategy
from src.mt5.market_data import MarketData
from src.utils.indicators import add_all_indicators, detect_ema_crossover


@dataclass
class TradeSignal:
    """Generated trade signal."""

    strategy_id: int
    symbol: str
    timeframe: str
    direction: str  # 'buy' or 'sell'
    entry_price: float
    sl_price: float
    tp1_price: float
    tp2_price: float
    tp3_price: Optional[float]
    suggested_lot_size: float
    confidence_score: float
    features: dict
    generated_at: datetime


class StrategyEngine:
    """Signal generation engine.

    Implements:
    - Multi-timeframe analysis
    - EMA crossover signals
    - ADX trend strength filter
    - ATR-based stop loss
    - Multi-target take profit levels
    """

    def __init__(self, user_id: Optional[int] = None):
        """Initialize strategy engine.

        Args:
            user_id: User ID for strategy lookup (optional, uses config)
        """
        self.user_id = user_id or (config.bot.user_id if config else 1)
        self.market_data = MarketData()

    def get_active_strategies(self) -> list[Strategy]:
        """Get all active strategies for user.

        Returns:
            List of active Strategy models.
        """
        with session_scope() as session:
            strategies = (
                session.query(Strategy)
                .filter(Strategy.user_id == self.user_id)
                .filter(Strategy.is_active == True)
                .all()
            )
            # Detach from session
            session.expunge_all()
            return strategies

    def analyze_strategy(self, strategy: Strategy) -> Optional[TradeSignal]:
        """Analyze market and generate signal for a strategy.

        Args:
            strategy: Strategy configuration

        Returns:
            TradeSignal if conditions met, None otherwise.
        """
        try:
            # Get market data for entry timeframe
            df_entry = self.market_data.get_rates(
                symbol=strategy.symbol,
                timeframe=strategy.timeframe_entry,
                count=100,
            )

            # Get market data for trend timeframe
            df_trend = self.market_data.get_rates(
                symbol=strategy.symbol,
                timeframe=strategy.timeframe_trend,
                count=100,
            )

            # Add indicators
            df_entry = add_all_indicators(
                df_entry,
                ema_fast=strategy.ema_fast,
                ema_slow=strategy.ema_slow,
                adx_period=14,
                atr_period=strategy.atr_period,
            )

            df_trend = add_all_indicators(
                df_trend,
                ema_fast=strategy.ema_fast,
                ema_slow=strategy.ema_slow,
            )

            # Check for signal
            signal = self._evaluate_entry(df_entry, df_trend, strategy)

            return signal

        except Exception as e:
            # Log error but don't crash
            print(f"Strategy analysis error: {e}")
            return None

    def _evaluate_entry(
        self,
        df_entry: pd.DataFrame,
        df_trend: pd.DataFrame,
        strategy: Strategy,
    ) -> Optional[TradeSignal]:
        """Evaluate entry conditions.

        Entry conditions:
        1. EMA crossover on entry timeframe
        2. Trend alignment on higher timeframe
        3. ADX above threshold

        Args:
            df_entry: Entry timeframe data with indicators
            df_trend: Trend timeframe data with indicators
            strategy: Strategy configuration

        Returns:
            TradeSignal if all conditions met, None otherwise.
        """
        current = df_entry.iloc[-1]

        # Check ADX filter
        adx_value = current["adx"]
        if pd.isna(adx_value) or adx_value < float(strategy.adx_threshold):
            return None

        # Check EMA crossover
        crossover = detect_ema_crossover(df_entry)
        if crossover == "none":
            return None

        # Check trend alignment (higher timeframe)
        trend_current = df_trend.iloc[-1]
        if crossover == "buy" and trend_current["ema_fast"] <= trend_current["ema_slow"]:
            return None  # No buy against downtrend
        if crossover == "sell" and trend_current["ema_fast"] >= trend_current["ema_slow"]:
            return None  # No sell against uptrend

        # All conditions met - generate signal
        direction = crossover
        entry_price = current["close"]
        atr = current["atr"]

        # Calculate stop loss (ATR-based)
        sl_distance = atr * float(strategy.sl_atr_multiplier)
        if direction == "buy":
            sl_price = entry_price - sl_distance
        else:
            sl_price = entry_price + sl_distance

        # Calculate take profit levels (in price)
        # Gold: 1 pip = 0.10, so tp_pips * 0.10 = price distance
        pip_value = 0.10  # For XAUUSD
        tp1_distance = float(strategy.tp1_pips) * pip_value
        tp2_distance = float(strategy.tp2_pips) * pip_value
        tp3_distance = float(strategy.tp3_pips) * pip_value

        if direction == "buy":
            tp1_price = entry_price + tp1_distance
            tp2_price = entry_price + tp2_distance
            tp3_price = entry_price + tp3_distance
        else:
            tp1_price = entry_price - tp1_distance
            tp2_price = entry_price - tp2_distance
            tp3_price = entry_price - tp3_distance

        # Calculate confidence score (0-1)
        # Based on ADX strength and trend alignment
        confidence = min(adx_value / 50.0, 1.0)  # Normalize ADX to 0-1

        # Store indicator features
        features = {
            "ema_fast": float(current["ema_fast"]),
            "ema_slow": float(current["ema_slow"]),
            "adx": float(adx_value),
            "atr": float(atr),
            "plus_di": float(current["plus_di"]) if not pd.isna(current["plus_di"]) else None,
            "minus_di": float(current["minus_di"]) if not pd.isna(current["minus_di"]) else None,
        }

        return TradeSignal(
            strategy_id=strategy.id,
            symbol=strategy.symbol,
            timeframe=strategy.timeframe_entry,
            direction=direction,
            entry_price=entry_price,
            sl_price=sl_price,
            tp1_price=tp1_price,
            tp2_price=tp2_price,
            tp3_price=tp3_price,
            suggested_lot_size=0.01,  # Default, will be calculated by risk manager
            confidence_score=confidence,
            features=features,
            generated_at=datetime.now(),
        )

    def save_signal(
        self,
        signal: TradeSignal,
        was_executed: bool = False,
        skip_reason: Optional[str] = None,
        resulting_trade_id: Optional[int] = None,
    ) -> int:
        """Save signal to database.

        Args:
            signal: Generated trade signal
            was_executed: Whether the signal was executed
            skip_reason: Reason if signal was skipped
            resulting_trade_id: Trade ID if executed

        Returns:
            Signal ID
        """
        with session_scope() as session:
            db_signal = SignalModel(
                strategy_id=signal.strategy_id,
                symbol=signal.symbol,
                timeframe=signal.timeframe,
                direction=signal.direction,
                entry_price=Decimal(str(signal.entry_price)),
                sl_price=Decimal(str(signal.sl_price)),
                tp1_price=Decimal(str(signal.tp1_price)),
                tp2_price=Decimal(str(signal.tp2_price)),
                tp3_price=Decimal(str(signal.tp3_price)) if signal.tp3_price else None,
                suggested_lot_size=Decimal(str(signal.suggested_lot_size)),
                confidence_score=Decimal(str(signal.confidence_score)),
                features=json.dumps(signal.features),
                was_executed=was_executed,
                skip_reason=skip_reason,
                resulting_trade_id=resulting_trade_id,
                generated_at=signal.generated_at,
            )
            session.add(db_signal)
            session.flush()
            signal_id = db_signal.id

        return signal_id

    def scan_all_strategies(self) -> list[TradeSignal]:
        """Scan all active strategies for signals.

        Returns:
            List of generated signals.
        """
        signals = []
        strategies = self.get_active_strategies()

        for strategy in strategies:
            signal = self.analyze_strategy(strategy)
            if signal:
                signals.append(signal)

        return signals
