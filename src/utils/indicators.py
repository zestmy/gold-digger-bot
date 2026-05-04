"""Technical indicators for trading strategy.

Provides EMA, ADX, and ATR calculations using pandas and ta library.
"""

import pandas as pd
import ta


def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    """Calculate Exponential Moving Average.

    Args:
        series: Price series (typically close prices)
        period: EMA period

    Returns:
        EMA series
    """
    return ta.trend.EMAIndicator(series, window=period).ema_indicator()


def calculate_sma(series: pd.Series, period: int) -> pd.Series:
    """Calculate Simple Moving Average.

    Args:
        series: Price series
        period: SMA period

    Returns:
        SMA series
    """
    return ta.trend.SMAIndicator(series, window=period).sma_indicator()


def calculate_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    """Calculate Average Directional Index.

    ADX measures trend strength (not direction):
    - 0-25: Weak/No trend
    - 25-50: Strong trend
    - 50-75: Very strong trend
    - 75-100: Extremely strong trend

    Args:
        high: High price series
        low: Low price series
        close: Close price series
        period: ADX period (default 14)

    Returns:
        ADX series
    """
    return ta.trend.ADXIndicator(high, low, close, window=period).adx()


def calculate_plus_di(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    """Calculate +DI (Positive Directional Indicator).

    Args:
        high: High price series
        low: Low price series
        close: Close price series
        period: DI period (default 14)

    Returns:
        +DI series
    """
    return ta.trend.ADXIndicator(high, low, close, window=period).adx_pos()


def calculate_minus_di(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    """Calculate -DI (Negative Directional Indicator).

    Args:
        high: High price series
        low: Low price series
        close: Close price series
        period: DI period (default 14)

    Returns:
        -DI series
    """
    return ta.trend.ADXIndicator(high, low, close, window=period).adx_neg()


def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    """Calculate Average True Range.

    ATR measures volatility and is used for:
    - Stop loss placement
    - Position sizing
    - Volatility filtering

    Args:
        high: High price series
        low: Low price series
        close: Close price series
        period: ATR period (default 14)

    Returns:
        ATR series in price units
    """
    return ta.volatility.AverageTrueRange(high, low, close, window=period).average_true_range()


def calculate_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Calculate Relative Strength Index.

    Args:
        close: Close price series
        period: RSI period (default 14)

    Returns:
        RSI series (0-100)
    """
    return ta.momentum.RSIIndicator(close, window=period).rsi()


def add_all_indicators(
    df: pd.DataFrame,
    ema_fast: int = 8,
    ema_slow: int = 21,
    adx_period: int = 14,
    atr_period: int = 14,
) -> pd.DataFrame:
    """Add all strategy indicators to a DataFrame.

    Args:
        df: DataFrame with 'open', 'high', 'low', 'close' columns
        ema_fast: Fast EMA period
        ema_slow: Slow EMA period
        adx_period: ADX period
        atr_period: ATR period

    Returns:
        DataFrame with added indicator columns:
        - ema_fast, ema_slow
        - adx, plus_di, minus_di
        - atr
    """
    # EMAs
    df["ema_fast"] = calculate_ema(df["close"], ema_fast)
    df["ema_slow"] = calculate_ema(df["close"], ema_slow)

    # ADX and Directional Indicators
    df["adx"] = calculate_adx(df["high"], df["low"], df["close"], adx_period)
    df["plus_di"] = calculate_plus_di(df["high"], df["low"], df["close"], adx_period)
    df["minus_di"] = calculate_minus_di(df["high"], df["low"], df["close"], adx_period)

    # ATR
    df["atr"] = calculate_atr(df["high"], df["low"], df["close"], atr_period)

    return df


def detect_ema_crossover(df: pd.DataFrame) -> str:
    """Detect EMA crossover signal.

    Requires df to have 'ema_fast' and 'ema_slow' columns.

    Args:
        df: DataFrame with EMA columns

    Returns:
        'buy' if fast crosses above slow
        'sell' if fast crosses below slow
        'none' if no crossover
    """
    if len(df) < 2:
        return "none"

    current = df.iloc[-1]
    previous = df.iloc[-2]

    # Buy: fast crosses above slow
    if previous["ema_fast"] <= previous["ema_slow"] and current["ema_fast"] > current["ema_slow"]:
        return "buy"

    # Sell: fast crosses below slow
    if previous["ema_fast"] >= previous["ema_slow"] and current["ema_fast"] < current["ema_slow"]:
        return "sell"

    return "none"


def get_trend_direction(df: pd.DataFrame) -> str:
    """Get current trend direction from EMAs.

    Args:
        df: DataFrame with EMA columns

    Returns:
        'bullish' if fast > slow
        'bearish' if fast < slow
        'neutral' if equal
    """
    if len(df) < 1:
        return "neutral"

    current = df.iloc[-1]

    if current["ema_fast"] > current["ema_slow"]:
        return "bullish"
    elif current["ema_fast"] < current["ema_slow"]:
        return "bearish"
    else:
        return "neutral"
