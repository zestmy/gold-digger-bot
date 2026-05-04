"""Tests for risk management."""

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from src.trading.risk import RiskManager, PositionSize, RiskCheckResult
from src.trading.strategy import TradeSignal


@pytest.fixture
def mock_settings():
    """Create mock bot settings."""
    settings = MagicMock()
    settings.is_active = True
    settings.risk_percentage = Decimal("1.00")
    settings.max_daily_loss_percentage = Decimal("3.00")
    settings.max_concurrent_trades = 3
    settings.get_allowed_sessions.return_value = ["london", "newyork"]
    return settings


@pytest.fixture
def sample_signal():
    """Create sample trade signal."""
    return TradeSignal(
        strategy_id=1,
        symbol="XAUUSD",
        timeframe="M15",
        direction="buy",
        entry_price=2000.0,
        sl_price=1990.0,  # 10 pips / 100 points SL
        tp1_price=2010.0,
        tp2_price=2020.0,
        tp3_price=2030.0,
        suggested_lot_size=0.01,
        confidence_score=0.75,
        features={},
        generated_at=datetime.now(),
    )


class TestPositionSizing:
    """Tests for position sizing calculations."""

    def test_lot_size_calculation(self, sample_signal, mock_settings):
        """Test correct lot size calculation."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            # Mock market data
            rm.market_data = MagicMock()
            rm.market_data.calculate_pip_value.return_value = 10.0  # $10 per pip per lot
            rm.market_data.get_symbol_info.return_value = MagicMock(
                volume_min=0.01,
                volume_max=100.0,
            )

            position = rm.calculate_position_size(sample_signal, account_balance=10000.0)

            # With 1% risk on $10,000 = $100 risk
            # SL is 100 pips (1990 to 2000 / 0.10)
            # Lot size = $100 / (100 pips * $10/pip) = 0.10 lots
            assert isinstance(position, PositionSize)
            assert position.lot_size > 0
            assert position.risk_amount == 100.0  # 1% of 10000

    def test_minimum_lot_size_enforced(self, sample_signal, mock_settings):
        """Test minimum lot size is enforced."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            rm.market_data = MagicMock()
            rm.market_data.calculate_pip_value.return_value = 1000.0  # Very high pip value
            rm.market_data.get_symbol_info.return_value = MagicMock(
                volume_min=0.01,
                volume_max=100.0,
            )

            position = rm.calculate_position_size(sample_signal, account_balance=100.0)

            # Should use minimum lot size
            assert position.lot_size >= 0.01


class TestDailyLossLimit:
    """Tests for daily loss limit checking."""

    def test_within_limit(self, mock_settings):
        """Test passes when within daily loss limit."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            with patch.object(rm, "get_daily_pnl", return_value=-50.0):
                result = rm.check_daily_loss_limit(account_balance=10000.0)

                assert result.passed is True

    def test_limit_exceeded(self, mock_settings):
        """Test fails when daily loss limit exceeded."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            # 3% of 10000 = $300 limit, loss of $350 exceeds it
            with patch.object(rm, "get_daily_pnl", return_value=-350.0):
                result = rm.check_daily_loss_limit(account_balance=10000.0)

                assert result.passed is False
                assert "limit" in result.reason.lower()


class TestConcurrentTrades:
    """Tests for concurrent trade limit checking."""

    def test_within_limit(self, mock_settings):
        """Test passes when under concurrent trade limit."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            with patch.object(rm, "get_open_trade_count", return_value=2):
                result = rm.check_max_concurrent_trades()

                assert result.passed is True

    def test_limit_reached(self, mock_settings):
        """Test fails when concurrent trade limit reached."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            with patch.object(rm, "get_open_trade_count", return_value=3):
                result = rm.check_max_concurrent_trades()

                assert result.passed is False
                assert "concurrent" in result.reason.lower()


class TestSessionFilter:
    """Tests for session filtering."""

    def test_london_session_allowed(self, mock_settings):
        """Test London session is allowed."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            rm.market_data = MagicMock()
            rm.market_data.get_current_session.return_value = "london"

            result = rm.check_session_allowed()

            assert result.passed is True

    def test_asia_session_blocked(self, mock_settings):
        """Test Asia session is blocked by default."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            rm.market_data = MagicMock()
            rm.market_data.get_current_session.return_value = "asia"

            result = rm.check_session_allowed()

            assert result.passed is False
            assert "session" in result.reason.lower()


class TestBotActive:
    """Tests for bot active status checking."""

    def test_bot_active(self, mock_settings):
        """Test passes when bot is active."""
        mock_settings.is_active = True

        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)
            result = rm.check_bot_active()

            assert result.passed is True

    def test_bot_inactive(self, mock_settings):
        """Test fails when bot is inactive."""
        mock_settings.is_active = False

        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)
            result = rm.check_bot_active()

            assert result.passed is False
            assert "active" in result.reason.lower()


class TestValidateTrade:
    """Tests for full trade validation."""

    def test_all_checks_pass(self, sample_signal, mock_settings):
        """Test validation passes when all checks pass."""
        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            # Mock all checks to pass
            with patch.object(rm, "get_daily_pnl", return_value=0):
                with patch.object(rm, "get_open_trade_count", return_value=0):
                    rm.market_data = MagicMock()
                    rm.market_data.get_current_session.return_value = "london"
                    rm.market_data.calculate_pip_value.return_value = 10.0
                    rm.market_data.get_symbol_info.return_value = MagicMock(
                        volume_min=0.01,
                        volume_max=100.0,
                    )

                    result = rm.validate_trade(
                        signal=sample_signal,
                        account_balance=10000.0,
                        broker_account_id=1,
                    )

                    assert result.passed is True
                    assert result.adjusted_lot_size is not None
                    assert result.adjusted_lot_size > 0

    def test_fails_on_first_failed_check(self, sample_signal, mock_settings):
        """Test validation fails immediately on first failed check."""
        mock_settings.is_active = False  # Bot inactive

        with patch.object(RiskManager, "get_settings", return_value=mock_settings):
            rm = RiskManager(user_id=1)

            result = rm.validate_trade(
                signal=sample_signal,
                account_balance=10000.0,
                broker_account_id=1,
            )

            assert result.passed is False
            assert "active" in result.reason.lower()
