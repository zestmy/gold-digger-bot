"""Market data retrieval from MetaTrader 5.

Provides OHLC rates, tick data, and symbol information.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import MetaTrader5 as mt5
import pandas as pd

from src.config import config


# MT5 timeframe mapping
TIMEFRAMES = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
    "W1": mt5.TIMEFRAME_W1,
    "MN1": mt5.TIMEFRAME_MN1,
}


@dataclass
class TickData:
    """Current market tick data."""

    symbol: str
    bid: float
    ask: float
    spread: float
    time: datetime


@dataclass
class SymbolInfo:
    """Trading symbol information."""

    name: str
    description: str
    currency_base: str
    currency_profit: str
    digits: int
    point: float
    tick_size: float
    tick_value: float
    volume_min: float
    volume_max: float
    volume_step: float
    spread: int
    trade_mode: int
    trade_allowed: bool


class MarketDataError(Exception):
    """Custom exception for market data errors."""

    pass


class MarketData:
    """Market data retrieval from MT5.

    Provides:
    - OHLC rates for any timeframe
    - Current bid/ask prices
    - Symbol specifications
    """

    def __init__(self, default_symbol: Optional[str] = None):
        """Initialize market data provider.

        Args:
            default_symbol: Default trading symbol (optional, uses config)
        """
        self.default_symbol = default_symbol or (
            config.trading.symbol if config else "XAUUSD"
        )

    def get_rates(
        self,
        symbol: Optional[str] = None,
        timeframe: str = "M15",
        count: int = 100,
        from_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get OHLC rates for a symbol.

        Args:
            symbol: Trading symbol (optional, uses default)
            timeframe: Timeframe string (M1, M5, M15, H1, etc.)
            count: Number of bars to retrieve
            from_date: Start date for historical data

        Returns:
            DataFrame with columns: time, open, high, low, close, tick_volume, spread

        Raises:
            MarketDataError: If unable to retrieve rates.
        """
        symbol = symbol or self.default_symbol
        tf = TIMEFRAMES.get(timeframe.upper())

        if tf is None:
            raise MarketDataError(f"Invalid timeframe: {timeframe}")

        if from_date:
            rates = mt5.copy_rates_from(symbol, tf, from_date, count)
        else:
            rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)

        if rates is None or len(rates) == 0:
            error = mt5.last_error()
            raise MarketDataError(f"Failed to get rates for {symbol}: {error}")

        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        return df

    def get_tick(self, symbol: Optional[str] = None) -> TickData:
        """Get current tick data for a symbol.

        Args:
            symbol: Trading symbol (optional, uses default)

        Returns:
            TickData with current bid/ask/spread.

        Raises:
            MarketDataError: If unable to retrieve tick.
        """
        symbol = symbol or self.default_symbol
        tick = mt5.symbol_info_tick(symbol)

        if tick is None:
            error = mt5.last_error()
            raise MarketDataError(f"Failed to get tick for {symbol}: {error}")

        spread = tick.ask - tick.bid
        return TickData(
            symbol=symbol,
            bid=tick.bid,
            ask=tick.ask,
            spread=spread,
            time=datetime.fromtimestamp(tick.time),
        )

    def get_symbol_info(self, symbol: Optional[str] = None) -> SymbolInfo:
        """Get symbol specifications.

        Args:
            symbol: Trading symbol (optional, uses default)

        Returns:
            SymbolInfo with symbol specifications.

        Raises:
            MarketDataError: If unable to retrieve symbol info.
        """
        symbol = symbol or self.default_symbol

        # Ensure symbol is selected in Market Watch
        if not mt5.symbol_select(symbol, True):
            raise MarketDataError(f"Failed to select symbol {symbol}")

        info = mt5.symbol_info(symbol)
        if info is None:
            error = mt5.last_error()
            raise MarketDataError(f"Failed to get info for {symbol}: {error}")

        return SymbolInfo(
            name=info.name,
            description=info.description,
            currency_base=info.currency_base,
            currency_profit=info.currency_profit,
            digits=info.digits,
            point=info.point,
            tick_size=info.trade_tick_size,
            tick_value=info.trade_tick_value,
            volume_min=info.volume_min,
            volume_max=info.volume_max,
            volume_step=info.volume_step,
            spread=info.spread,
            trade_mode=info.trade_mode,
            trade_allowed=info.trade_mode != 0,
        )

    def get_spread_pips(self, symbol: Optional[str] = None) -> float:
        """Get current spread in pips.

        Args:
            symbol: Trading symbol (optional, uses default)

        Returns:
            Spread in pips.
        """
        symbol = symbol or self.default_symbol
        tick = self.get_tick(symbol)
        info = self.get_symbol_info(symbol)

        # For gold (XAUUSD), 1 pip = 0.1 (1 point = 0.01)
        # spread_pips = spread / point / 10
        spread_pips = tick.spread / info.point / 10
        return round(spread_pips, 2)

    def calculate_pip_value(
        self,
        symbol: Optional[str] = None,
        lot_size: float = 1.0,
    ) -> float:
        """Calculate pip value in account currency.

        Args:
            symbol: Trading symbol (optional, uses default)
            lot_size: Position size in lots

        Returns:
            Value of 1 pip in account currency.
        """
        symbol = symbol or self.default_symbol
        info = self.get_symbol_info(symbol)

        # Pip value = tick_value * (pip_size / tick_size) * lot_size
        # For gold: pip = 0.1, tick = 0.01, so pip/tick = 10
        pip_size = info.point * 10  # 1 pip = 10 points for gold
        pip_value = info.tick_value * (pip_size / info.tick_size) * lot_size
        return round(pip_value, 2)

    def is_market_open(self, symbol: Optional[str] = None) -> bool:
        """Check if market is currently open for trading.

        Args:
            symbol: Trading symbol (optional, uses default)

        Returns:
            True if market is open.
        """
        symbol = symbol or self.default_symbol
        info = mt5.symbol_info(symbol)

        if info is None:
            return False

        # trade_mode: 0 = disabled, 1 = long only, 2 = short only, 4 = full
        return info.trade_mode != 0

    def get_current_session(self) -> str:
        """Determine current trading session based on UTC time.

        Returns:
            Session name: 'sydney', 'tokyo', 'london', 'newyork', or 'closed'
        """
        utc_hour = datetime.utcnow().hour

        # Approximate session times (UTC)
        # Sydney: 22:00 - 07:00
        # Tokyo: 00:00 - 09:00
        # London: 07:00 - 16:00
        # New York: 12:00 - 21:00

        if 7 <= utc_hour < 12:
            return "london"
        elif 12 <= utc_hour < 16:
            return "london_newyork"  # Overlap
        elif 16 <= utc_hour < 21:
            return "newyork"
        elif 22 <= utc_hour or utc_hour < 7:
            return "asia"  # Sydney/Tokyo
        else:
            return "transition"
