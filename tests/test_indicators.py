"""Tests for technical indicators."""

import pandas as pd
import pytest
import numpy as np

from src.utils.indicators import (
    calculate_ema,
    calculate_atr,
    calculate_adx,
    add_all_indicators,
    detect_ema_crossover,
    get_trend_direction,
)


@pytest.fixture
def sample_ohlc_data() -> pd.DataFrame:
    """Create sample OHLC data for testing."""
    np.random.seed(42)
    n = 100

    # Generate random walk price data
    close = 2000 + np.cumsum(np.random.randn(n) * 5)
    high = close + np.abs(np.random.randn(n) * 3)
    low = close - np.abs(np.random.randn(n) * 3)
    open_price = close + np.random.randn(n) * 2

    return pd.DataFrame({
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
    })


class TestEMA:
    """Tests for EMA calculation."""

    def test_ema_length(self, sample_ohlc_data):
        """EMA should have same length as input."""
        ema = calculate_ema(sample_ohlc_data["close"], 8)
        assert len(ema) == len(sample_ohlc_data)

    def test_ema_values_reasonable(self, sample_ohlc_data):
        """EMA values should be close to price."""
        ema = calculate_ema(sample_ohlc_data["close"], 8)
        # Skip NaN values at beginning
        valid_ema = ema.dropna()
        valid_close = sample_ohlc_data["close"].iloc[-len(valid_ema):]

        # EMA should be within reasonable range of close
        diff = (valid_ema.values - valid_close.values).mean()
        assert abs(diff) < 50  # Average difference less than 50

    def test_fast_ema_more_reactive(self, sample_ohlc_data):
        """Faster EMA should react more quickly to price changes."""
        ema_fast = calculate_ema(sample_ohlc_data["close"], 8)
        ema_slow = calculate_ema(sample_ohlc_data["close"], 21)

        # Calculate variance - fast EMA should have higher variance
        fast_var = ema_fast.dropna().var()
        slow_var = ema_slow.dropna().var()

        assert fast_var >= slow_var * 0.8  # Fast should be at least 80% as variable


class TestATR:
    """Tests for ATR calculation."""

    def test_atr_positive(self, sample_ohlc_data):
        """ATR should always be positive."""
        atr = calculate_atr(
            sample_ohlc_data["high"],
            sample_ohlc_data["low"],
            sample_ohlc_data["close"],
            14,
        )
        valid_atr = atr.dropna()
        assert (valid_atr > 0).all()

    def test_atr_reasonable_range(self, sample_ohlc_data):
        """ATR should be within reasonable range."""
        atr = calculate_atr(
            sample_ohlc_data["high"],
            sample_ohlc_data["low"],
            sample_ohlc_data["close"],
            14,
        )
        valid_atr = atr.dropna()

        # ATR should be less than 5% of average price
        avg_price = sample_ohlc_data["close"].mean()
        assert valid_atr.mean() < avg_price * 0.05


class TestADX:
    """Tests for ADX calculation."""

    def test_adx_range(self, sample_ohlc_data):
        """ADX should be between 0 and 100."""
        adx = calculate_adx(
            sample_ohlc_data["high"],
            sample_ohlc_data["low"],
            sample_ohlc_data["close"],
            14,
        )
        valid_adx = adx.dropna()

        assert (valid_adx >= 0).all()
        assert (valid_adx <= 100).all()


class TestAddAllIndicators:
    """Tests for adding all indicators."""

    def test_all_columns_added(self, sample_ohlc_data):
        """All indicator columns should be added."""
        df = add_all_indicators(sample_ohlc_data)

        expected_cols = ["ema_fast", "ema_slow", "adx", "plus_di", "minus_di", "atr"]
        for col in expected_cols:
            assert col in df.columns

    def test_original_data_preserved(self, sample_ohlc_data):
        """Original OHLC data should be preserved."""
        df = add_all_indicators(sample_ohlc_data)

        for col in ["open", "high", "low", "close"]:
            assert col in df.columns
            assert df[col].equals(sample_ohlc_data[col])


class TestEMACrossover:
    """Tests for EMA crossover detection."""

    def test_bullish_crossover(self):
        """Detect bullish crossover (fast crosses above slow)."""
        df = pd.DataFrame({
            "ema_fast": [100, 99, 101],
            "ema_slow": [100, 100, 100],
        })
        assert detect_ema_crossover(df) == "buy"

    def test_bearish_crossover(self):
        """Detect bearish crossover (fast crosses below slow)."""
        df = pd.DataFrame({
            "ema_fast": [100, 101, 99],
            "ema_slow": [100, 100, 100],
        })
        assert detect_ema_crossover(df) == "sell"

    def test_no_crossover(self):
        """No crossover when EMAs don't cross."""
        df = pd.DataFrame({
            "ema_fast": [101, 102, 103],
            "ema_slow": [100, 100, 100],
        })
        assert detect_ema_crossover(df) == "none"

    def test_insufficient_data(self):
        """Handle insufficient data gracefully."""
        df = pd.DataFrame({
            "ema_fast": [100],
            "ema_slow": [100],
        })
        assert detect_ema_crossover(df) == "none"


class TestTrendDirection:
    """Tests for trend direction detection."""

    def test_bullish_trend(self):
        """Detect bullish trend."""
        df = pd.DataFrame({
            "ema_fast": [101],
            "ema_slow": [100],
        })
        assert get_trend_direction(df) == "bullish"

    def test_bearish_trend(self):
        """Detect bearish trend."""
        df = pd.DataFrame({
            "ema_fast": [99],
            "ema_slow": [100],
        })
        assert get_trend_direction(df) == "bearish"

    def test_neutral(self):
        """Detect neutral when EMAs are equal."""
        df = pd.DataFrame({
            "ema_fast": [100.0],
            "ema_slow": [100.0],
        })
        assert get_trend_direction(df) == "neutral"
