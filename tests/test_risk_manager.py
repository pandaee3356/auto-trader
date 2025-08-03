"""
Unit tests for the RiskManager class.

This module contains comprehensive tests for all risk management functionality
including position sizing, stop-loss calculation, take-profit levels,
and drawdown monitoring.
"""

from datetime import datetime
from unittest.mock import patch

import pytest

from src.config import TradingConfig
from src.models.data_models import TradingSignal
from src.services.risk_manager import RiskManager


class TestRiskManager:
    """Test cases for the RiskManager class."""

    @pytest.fixture
    def config(self):
        """Create a test configuration."""
        return TradingConfig(
            risk_per_trade=0.02,
            max_daily_loss=0.06,
            max_drawdown=0.15,
            atr_multiplier=2.0,
            risk_reward_ratios=[2.0, 3.0],
        )

    @pytest.fixture
    def risk_manager(self, config):
        """Create a RiskManager instance for testing."""
        return RiskManager(config)

    def test_init(self, config):
        """Test RiskManager initialization."""
        rm = RiskManager(config)

        assert rm.config == config
        assert rm.daily_pnl == 0.0
        assert rm.peak_balance == 0.0
        assert rm.current_balance == 0.0
        assert rm.daily_trades == 0
        assert not rm.circuit_breaker_active
        assert rm.position_size_reduction_factor == 1.0
        assert rm.consecutive_losses == 0
        assert rm.max_consecutive_losses == 5

    def test_calculate_position_size_basic(self, risk_manager):
        """Test basic position size calculation."""
        account_balance = 10000.0
        stop_distance = 0.01  # 1% stop distance
        entry_price = 100.0

        position_size = risk_manager.calculate_position_size(
            account_balance, None, stop_distance, entry_price
        )

        # Expected: (10000 * 0.02) / 0.01 = 20000
        expected_size = (account_balance * 0.02) / stop_distance
        assert position_size == expected_size

    def test_calculate_position_size_custom_risk(self, risk_manager):
        """Test position size calculation with custom risk percentage."""
        account_balance = 10000.0
        risk_percentage = 0.05  # 5% risk
        stop_distance = 0.02
        entry_price = 50.0

        position_size = risk_manager.calculate_position_size(
            account_balance, risk_percentage, stop_distance, entry_price
        )

        expected_size = (account_balance * risk_percentage) / stop_distance
        assert position_size == expected_size

    def test_calculate_position_size_minimum_size(self, risk_manager):
        """Test position size calculation with minimum size enforcement."""
        account_balance = 100.0  # Small balance
        stop_distance = 10.0  # Large stop distance
        entry_price = 100.0

        position_size = risk_manager.calculate_position_size(
            account_balance, None, stop_distance, entry_price
        )

        # Should respect risk percentage: (100 * 0.02) / 10 = 0.2
        expected_size = (account_balance * 0.02) / stop_distance
        assert position_size == expected_size

    def test_calculate_position_size_circuit_breaker(self, risk_manager):
        """Test position size calculation when circuit breaker is active."""
        risk_manager.circuit_breaker_active = True

        position_size = risk_manager.calculate_position_size(10000.0, None, 0.01, 100.0)

        assert position_size == 0.0

    def test_calculate_position_size_invalid_params(self, risk_manager):
        """Test position size calculation with invalid parameters."""
        # Test negative account balance
        with pytest.raises(ValueError, match="Account balance must be positive"):
            risk_manager.calculate_position_size(-1000.0, None, 0.01, 100.0)

        # Test zero entry price
        with pytest.raises(ValueError, match="Entry price must be positive"):
            risk_manager.calculate_position_size(10000.0, None, 0.01, 0.0)

        # Test negative stop distance
        with pytest.raises(ValueError, match="Stop distance must be positive"):
            risk_manager.calculate_position_size(10000.0, None, -0.01, 100.0)

        # Test invalid risk percentage
        with pytest.raises(ValueError, match="Risk percentage must be between 0 and 1"):
            risk_manager.calculate_position_size(10000.0, 1.5, 0.01, 100.0)

    def test_set_stop_loss_buy_atr_only(self, risk_manager):
        """Test stop-loss calculation for BUY order using ATR only."""
        entry_price = 100.0
        direction = "BUY"
        atr_value = 2.0

        stop_loss = risk_manager.set_stop_loss(entry_price, direction, atr_value)

        # Expected: 100.0 - (2.0 * 2.0) = 96.0
        expected_stop = entry_price - (atr_value * risk_manager.config.atr_multiplier)
        assert stop_loss == expected_stop

    def test_set_stop_loss_sell_atr_only(self, risk_manager):
        """Test stop-loss calculation for SELL order using ATR only."""
        entry_price = 100.0
        direction = "SELL"
        atr_value = 1.5

        stop_loss = risk_manager.set_stop_loss(entry_price, direction, atr_value)

        # Expected: 100.0 + (1.5 * 2.0) = 103.0
        expected_stop = entry_price + (atr_value * risk_manager.config.atr_multiplier)
        assert stop_loss == expected_stop

    def test_set_stop_loss_buy_with_swing_levels(self, risk_manager):
        """Test stop-loss calculation for BUY order with swing levels."""
        entry_price = 100.0
        direction = "BUY"
        atr_value = 2.0
        swing_levels = {"swing_low": 95.0, "swing_high": 105.0}

        stop_loss = risk_manager.set_stop_loss(
            entry_price, direction, atr_value, swing_levels
        )

        # Should use the higher of ATR stop (96.0) or swing stop (94.525)
        atr_stop = entry_price - (atr_value * 2.0)  # 96.0
        swing_stop = swing_levels["swing_low"] * 0.995  # 94.525
        expected_stop = max(atr_stop, swing_stop)
        assert stop_loss == expected_stop

    def test_set_stop_loss_sell_with_swing_levels(self, risk_manager):
        """Test stop-loss calculation for SELL order with swing levels."""
        entry_price = 100.0
        direction = "SELL"
        atr_value = 1.5
        swing_levels = {"swing_low": 95.0, "swing_high": 105.0}

        stop_loss = risk_manager.set_stop_loss(
            entry_price, direction, atr_value, swing_levels
        )

        # Should use the lower of ATR stop (103.0) or swing stop (105.525)
        atr_stop = entry_price + (atr_value * 2.0)  # 103.0
        swing_stop = swing_levels["swing_high"] * 1.005  # 105.525
        expected_stop = min(atr_stop, swing_stop)
        assert stop_loss == expected_stop

    def test_set_stop_loss_maximum_distance_adjustment(self, risk_manager):
        """Test stop-loss adjustment when distance exceeds maximum."""
        entry_price = 100.0
        direction = "BUY"
        atr_value = 10.0  # Very high ATR that would create >5% stop

        stop_loss = risk_manager.set_stop_loss(entry_price, direction, atr_value)

        # Should be adjusted to maximum 5% distance
        max_stop = entry_price - (entry_price * 0.05)  # 95.0
        assert stop_loss == max_stop

    def test_set_stop_loss_minimum_distance_adjustment(self, risk_manager):
        """Test stop-loss adjustment when distance is below minimum."""
        entry_price = 100.0
        direction = "BUY"
        atr_value = 0.1  # Very low ATR that would create <0.5% stop

        stop_loss = risk_manager.set_stop_loss(entry_price, direction, atr_value)

        # Should be adjusted to minimum 0.5% distance
        min_stop = entry_price - (entry_price * 0.005)  # 99.5
        assert stop_loss == min_stop

    def test_set_stop_loss_invalid_params(self, risk_manager):
        """Test stop-loss calculation with invalid parameters."""
        # Test invalid entry price
        with pytest.raises(ValueError, match="Entry price must be positive"):
            risk_manager.set_stop_loss(0.0, "BUY", 2.0)

        # Test invalid direction
        with pytest.raises(ValueError, match="Direction must be 'BUY' or 'SELL'"):
            risk_manager.set_stop_loss(100.0, "INVALID", 2.0)

        # Test invalid ATR
        with pytest.raises(ValueError, match="ATR value must be positive"):
            risk_manager.set_stop_loss(100.0, "BUY", 0.0)

    def test_set_take_profit_basic(self, risk_manager):
        """Test basic take-profit calculation."""
        entry_price = 100.0
        stop_loss = 95.0  # 5 point risk
        direction = "BUY"

        tp_levels = risk_manager.set_take_profit(entry_price, stop_loss, direction)

        # Risk distance = 5.0
        # Expected TPs: 100 + (5 * 2) = 110, 100 + (5 * 3) = 115
        expected_tps = [110.0, 115.0]
        assert tp_levels == expected_tps

    def test_set_take_profit_sell_order(self, risk_manager):
        """Test take-profit calculation for SELL order."""
        entry_price = 100.0
        stop_loss = 105.0  # 5 point risk
        direction = "SELL"

        tp_levels = risk_manager.set_take_profit(entry_price, stop_loss, direction)

        # Risk distance = 5.0
        # Expected TPs: 100 - (5 * 2) = 90, 100 - (5 * 3) = 85
        expected_tps = [90.0, 85.0]
        assert tp_levels == expected_tps

    def test_set_take_profit_custom_ratios(self, risk_manager):
        """Test take-profit calculation with custom risk-reward ratios."""
        entry_price = 100.0
        stop_loss = 98.0  # 2 point risk
        direction = "BUY"
        custom_ratios = [1.5, 2.5, 4.0]

        tp_levels = risk_manager.set_take_profit(
            entry_price, stop_loss, direction, custom_ratios
        )

        # Risk distance = 2.0
        # Expected TPs: 103, 105, 108
        expected_tps = [103.0, 105.0, 108.0]
        assert tp_levels == expected_tps

    def test_set_take_profit_invalid_params(self, risk_manager):
        """Test take-profit calculation with invalid parameters."""
        # Test invalid entry price
        with pytest.raises(ValueError, match="Entry price must be positive"):
            risk_manager.set_take_profit(0.0, 95.0, "BUY")

        # Test invalid stop loss
        with pytest.raises(ValueError, match="Stop loss must be positive"):
            risk_manager.set_take_profit(100.0, 0.0, "BUY")

        # Test invalid direction
        with pytest.raises(ValueError, match="Direction must be 'BUY' or 'SELL'"):
            risk_manager.set_take_profit(100.0, 95.0, "INVALID")

        # Test invalid stop loss position for BUY
        with pytest.raises(
            ValueError, match="For BUY orders, stop loss must be below entry price"
        ):
            risk_manager.set_take_profit(100.0, 105.0, "BUY")

        # Test invalid stop loss position for SELL
        with pytest.raises(
            ValueError, match="For SELL orders, stop loss must be above entry price"
        ):
            risk_manager.set_take_profit(100.0, 95.0, "SELL")

    def test_check_daily_limits_within_limits(self, risk_manager):
        """Test daily limits check when within limits."""
        risk_manager.current_balance = 10000.0
        risk_manager.daily_pnl = -100.0  # Small loss

        result = risk_manager.check_daily_limits(50.0)  # Small potential loss

        assert result is True

    def test_check_daily_limits_exceeded(self, risk_manager):
        """Test daily limits check when limits would be exceeded."""
        risk_manager.current_balance = 10000.0
        risk_manager.daily_pnl = -500.0  # Already significant loss

        # Max daily loss = 10000 * 0.06 = 600
        # Current loss + potential loss = 500 + 200 = 700 > 600
        result = risk_manager.check_daily_limits(200.0)

        assert result is False

    @patch("src.services.risk_manager.datetime")
    def test_check_daily_limits_new_day_reset(self, mock_datetime, risk_manager):
        """Test daily limits reset on new day."""
        # Set up current day
        current_date = datetime(2024, 1, 1).date()
        mock_datetime.now.return_value.date.return_value = current_date

        # Set some daily P&L
        risk_manager.daily_pnl = -500.0
        risk_manager.last_reset_date = datetime(2023, 12, 31).date()  # Previous day

        # Check limits - should reset daily tracking
        result = risk_manager.check_daily_limits(100.0)

        assert result is True
        assert risk_manager.daily_pnl == 0.0
        assert risk_manager.last_reset_date == current_date

    def test_monitor_drawdown_no_drawdown(self, risk_manager):
        """Test drawdown monitoring with no drawdown."""
        current_balance = 10000.0

        result = risk_manager.monitor_drawdown(current_balance)

        assert result["current_drawdown"] == 0.0
        assert result["peak_balance"] == current_balance
        assert result["position_size_factor"] == 1.0
        assert not result["circuit_breaker_active"]
        assert result["actions_taken"] == []

    def test_monitor_drawdown_moderate(self, risk_manager):
        """Test drawdown monitoring with moderate drawdown."""
        # Set peak balance
        risk_manager.peak_balance = 10000.0
        current_balance = 9000.0  # 10% drawdown

        result = risk_manager.monitor_drawdown(current_balance)

        # 10% drawdown is above moderate threshold (7.5% = 15% * 0.5)
        assert result["current_drawdown"] == 0.1
        assert result["position_size_factor"] == 0.5
        assert "Position size reduced to 50%" in result["actions_taken"]

    def test_monitor_drawdown_high(self, risk_manager):
        """Test drawdown monitoring with high drawdown."""
        risk_manager.peak_balance = 10000.0
        current_balance = 8700.0  # 13% drawdown

        result = risk_manager.monitor_drawdown(current_balance)

        # 13% drawdown is above high threshold (11.25% = 15% * 0.75)
        assert result["current_drawdown"] == 0.13
        assert result["position_size_factor"] == 0.25
        assert "Position size reduced to 25%" in result["actions_taken"]

    def test_monitor_drawdown_maximum(self, risk_manager):
        """Test drawdown monitoring with maximum drawdown exceeded."""
        risk_manager.peak_balance = 10000.0
        current_balance = 8000.0  # 20% drawdown (exceeds 15% limit)

        result = risk_manager.monitor_drawdown(current_balance)

        assert result["current_drawdown"] == 0.2
        assert result["circuit_breaker_active"] is True
        assert result["position_size_factor"] == 0.0
        assert "Circuit breaker activated - trading halted" in result["actions_taken"]

    def test_monitor_drawdown_recovery(self, risk_manager):
        """Test drawdown monitoring during recovery."""
        risk_manager.peak_balance = 10000.0
        risk_manager.position_size_reduction_factor = 0.5  # Previously reduced
        current_balance = 9700.0  # 3% drawdown (below recovery threshold)

        result = risk_manager.monitor_drawdown(current_balance)

        # Should restore position sizing
        assert result["position_size_factor"] == 0.75  # Increased by 0.25
        assert "Position size restored to 75%" in result["actions_taken"]

    def test_update_daily_pnl_profit(self, risk_manager):
        """Test daily P&L update with profit."""
        initial_pnl = risk_manager.daily_pnl
        trade_pnl = 150.0

        risk_manager.update_daily_pnl(trade_pnl)

        assert risk_manager.daily_pnl == initial_pnl + trade_pnl
        assert risk_manager.daily_trades == 1
        assert risk_manager.consecutive_losses == 0

    def test_update_daily_pnl_loss(self, risk_manager):
        """Test daily P&L update with loss."""
        trade_pnl = -100.0

        risk_manager.update_daily_pnl(trade_pnl)

        assert risk_manager.daily_pnl == trade_pnl
        assert risk_manager.daily_trades == 1
        assert risk_manager.consecutive_losses == 1
        assert trade_pnl in risk_manager.daily_losses

    def test_update_daily_pnl_consecutive_losses_circuit_breaker(self, risk_manager):
        """Test circuit breaker activation due to consecutive losses."""
        # Create 5 consecutive losses
        for _ in range(5):
            risk_manager.update_daily_pnl(-50.0)

        assert risk_manager.consecutive_losses == 5
        assert risk_manager.circuit_breaker_active is True

    def test_get_risk_metrics(self, risk_manager):
        """Test getting current risk metrics."""
        # Set up some state
        risk_manager.daily_pnl = -200.0
        risk_manager.daily_trades = 3
        risk_manager.consecutive_losses = 2
        risk_manager.peak_balance = 10000.0
        risk_manager.current_balance = 9500.0
        risk_manager.position_size_reduction_factor = 0.75

        metrics = risk_manager.get_risk_metrics()

        assert metrics["daily_pnl"] == -200.0
        assert metrics["daily_trades"] == 3
        assert metrics["consecutive_losses"] == 2
        assert metrics["current_drawdown"] == 0.05  # (10000 - 9500) / 10000
        assert metrics["position_size_factor"] == 0.75
        assert metrics["risk_per_trade"] == 0.02

    def test_validate_trade_signal_valid(self, risk_manager):
        """Test trade signal validation with valid signal."""
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=100.0,
            stop_loss=95.0,
            take_profit=[110.0, 115.0],
            position_size=2.0,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Test signal",
        )

        result = risk_manager.validate_trade_signal(signal, 10000.0)

        assert result["valid"] is True
        assert len(result["reasons"]) == 0

    def test_validate_trade_signal_circuit_breaker(self, risk_manager):
        """Test trade signal validation with circuit breaker active."""
        risk_manager.circuit_breaker_active = True

        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=100.0,
            stop_loss=95.0,
            take_profit=[110.0],
            position_size=1.0,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Test signal",
        )

        result = risk_manager.validate_trade_signal(signal, 10000.0)

        assert result["valid"] is False
        assert "Circuit breaker is active" in result["reasons"]

    def test_validate_trade_signal_daily_limits(self, risk_manager):
        """Test trade signal validation with daily limits exceeded."""
        # Set up daily P&L near limit
        risk_manager.current_balance = 10000.0
        risk_manager.daily_pnl = -550.0  # Close to 6% limit (600)

        # Large position that would exceed daily limit
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=100.0,
            stop_loss=90.0,  # 10 point risk
            take_profit=[120.0],
            position_size=10.0,  # 10 * 10 = 100 potential loss
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Test signal",
        )

        result = risk_manager.validate_trade_signal(signal, 10000.0)

        assert result["valid"] is False
        assert "Daily loss limit would be exceeded" in result["reasons"]

    def test_validate_trade_signal_oversized_position(self, risk_manager):
        """Test trade signal validation with oversized position."""
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=100.0,
            stop_loss=95.0,  # 5 point risk
            take_profit=[110.0],
            position_size=100.0,  # Much larger than recommended
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Test signal",
        )

        result = risk_manager.validate_trade_signal(signal, 10000.0)

        # Should still be valid but with warnings and adjusted size
        assert result["valid"] is True
        assert len(result["warnings"]) > 0
        assert "Position size" in result["warnings"][0]
        assert result["adjusted_position_size"] < signal.position_size

    def test_validate_trade_signal_poor_risk_reward(self, risk_manager):
        """Test trade signal validation with poor risk-reward ratio."""
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=100.0,
            stop_loss=95.0,  # 5 point risk
            take_profit=[102.0],  # Only 2 point reward (0.4:1 ratio)
            position_size=2.0,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Test signal",
        )

        result = risk_manager.validate_trade_signal(signal, 10000.0)

        assert result["valid"] is True  # Still valid but with warning
        assert len(result["warnings"]) > 0
        assert "Risk-reward ratio" in result["warnings"][0]


class TestRiskManagerCircuitBreakers:
    """Additional tests specifically for circuit breaker functionality."""

    @pytest.fixture
    def config(self):
        """Create a test configuration."""
        return TradingConfig(
            risk_per_trade=0.02,
            max_daily_loss=0.06,
            max_drawdown=0.15,
            atr_multiplier=2.0,
            risk_reward_ratios=[2.0, 3.0],
        )

    @pytest.fixture
    def risk_manager(self, config):
        """Create a RiskManager instance for testing."""
        return RiskManager(config)

    def test_circuit_breaker_consecutive_losses(self, risk_manager):
        """Test circuit breaker activation due to consecutive losses."""
        # Simulate 5 consecutive losses
        for i in range(5):
            risk_manager.update_daily_pnl(-100.0)
            if i < 4:
                assert not risk_manager.circuit_breaker_active
            else:
                assert risk_manager.circuit_breaker_active

    def test_circuit_breaker_reset_on_profit(self, risk_manager):
        """Test circuit breaker reset when profit is made."""
        # Create consecutive losses
        for _ in range(3):
            risk_manager.update_daily_pnl(-100.0)

        assert risk_manager.consecutive_losses == 3

        # Make a profit - should reset consecutive losses
        risk_manager.update_daily_pnl(50.0)

        assert risk_manager.consecutive_losses == 0

    def test_circuit_breaker_maximum_drawdown(self, risk_manager):
        """Test circuit breaker activation due to maximum drawdown."""
        risk_manager.peak_balance = 10000.0

        # Simulate drawdown exceeding maximum (15%)
        current_balance = 8000.0  # 20% drawdown

        result = risk_manager.monitor_drawdown(current_balance)

        assert risk_manager.circuit_breaker_active
        assert result["circuit_breaker_active"]
        assert "Circuit breaker activated - trading halted" in result["actions_taken"]

    def test_circuit_breaker_deactivation_on_recovery(self, risk_manager):
        """Test circuit breaker deactivation during recovery."""
        # Set up drawdown scenario
        risk_manager.peak_balance = 10000.0
        risk_manager.circuit_breaker_active = True

        # Simulate recovery below threshold (4.5% = 15% * 0.3)
        current_balance = 9600.0  # 4% drawdown

        result = risk_manager.monitor_drawdown(current_balance)

        assert not risk_manager.circuit_breaker_active
        assert "Circuit breaker deactivated" in result["actions_taken"]

    @patch("src.services.risk_manager.datetime")
    def test_circuit_breaker_daily_reset(self, mock_datetime, risk_manager):
        """Test circuit breaker reset on new trading day."""
        # Set up circuit breaker activation
        risk_manager.circuit_breaker_active = True
        risk_manager.peak_balance = 10000.0
        risk_manager.current_balance = 9000.0  # 10% drawdown (below max)
        risk_manager.last_reset_date = datetime(2023, 12, 31).date()

        # Mock new day
        current_date = datetime(2024, 1, 1).date()
        mock_datetime.now.return_value.date.return_value = current_date

        # Check daily limits - should reset circuit breaker
        result = risk_manager.check_daily_limits(0.0, 10000.0)

        assert not risk_manager.circuit_breaker_active

    def test_position_size_reduction_moderate_drawdown(self, risk_manager):
        """Test position size reduction during moderate drawdown."""
        risk_manager.peak_balance = 10000.0

        # 8% drawdown (above 7.5% moderate threshold)
        current_balance = 9200.0

        risk_manager.monitor_drawdown(current_balance)

        assert risk_manager.position_size_reduction_factor == 0.5

    def test_position_size_reduction_high_drawdown(self, risk_manager):
        """Test position size reduction during high drawdown."""
        risk_manager.peak_balance = 10000.0

        # 12% drawdown (above 11.25% high threshold)
        current_balance = 8800.0

        risk_manager.monitor_drawdown(current_balance)

        assert risk_manager.position_size_reduction_factor == 0.25

    def test_position_size_restoration_during_recovery(self, risk_manager):
        """Test gradual position size restoration during recovery."""
        risk_manager.peak_balance = 10000.0
        risk_manager.position_size_reduction_factor = 0.25  # Previously reduced

        # Recovery to 3% drawdown (below 4.5% recovery threshold)
        current_balance = 9700.0

        risk_manager.monitor_drawdown(current_balance)

        # Should increase by 0.25
        assert risk_manager.position_size_reduction_factor == 0.5

    def test_daily_loss_limit_enforcement(self, risk_manager):
        """Test daily loss limit enforcement."""
        risk_manager.current_balance = 10000.0
        risk_manager.daily_pnl = -500.0  # Already lost $500

        # Max daily loss = $600 (6% of $10,000)
        # Potential loss of $200 would exceed limit
        result = risk_manager.check_daily_limits(200.0, 10000.0)

        assert not result

    def test_daily_loss_limit_within_bounds(self, risk_manager):
        """Test daily loss limit when within bounds."""
        risk_manager.current_balance = 10000.0
        risk_manager.daily_pnl = -400.0  # Lost $400

        # Max daily loss = $600 (6% of $10,000)
        # Potential loss of $100 would be within limit
        result = risk_manager.check_daily_limits(100.0, 10000.0)

        assert result

    def test_comprehensive_risk_metrics(self, risk_manager):
        """Test comprehensive risk metrics reporting."""
        # Set up various risk states
        risk_manager.daily_pnl = -300.0
        risk_manager.daily_trades = 5
        risk_manager.consecutive_losses = 2
        risk_manager.peak_balance = 10000.0
        risk_manager.current_balance = 9000.0
        risk_manager.position_size_reduction_factor = 0.75
        risk_manager.circuit_breaker_active = False

        metrics = risk_manager.get_risk_metrics()

        # Verify all metrics are present and correct
        assert metrics["daily_pnl"] == -300.0
        assert metrics["daily_trades"] == 5
        assert metrics["consecutive_losses"] == 2
        assert metrics["current_drawdown"] == 0.1  # 10% drawdown
        assert metrics["max_drawdown_limit"] == 0.15
        assert metrics["position_size_factor"] == 0.75
        assert not metrics["circuit_breaker_active"]
        assert metrics["peak_balance"] == 10000.0
        assert metrics["current_balance"] == 9000.0

    def test_circuit_breaker_prevents_new_positions(self, risk_manager):
        """Test that circuit breaker prevents new position calculations."""
        risk_manager.circuit_breaker_active = True

        position_size = risk_manager.calculate_position_size(10000.0, None, 0.01, 100.0)

        assert position_size == 0.0

    def test_drawdown_monitoring_invalid_balance(self, risk_manager):
        """Test drawdown monitoring with invalid balance."""
        with pytest.raises(ValueError, match="Current balance must be positive"):
            risk_manager.monitor_drawdown(-1000.0)

    def test_multiple_circuit_breaker_conditions(self, risk_manager):
        """Test multiple circuit breaker activation conditions."""
        # Set up both consecutive losses and drawdown conditions
        risk_manager.peak_balance = 10000.0

        # Create consecutive losses
        for _ in range(5):
            risk_manager.update_daily_pnl(-100.0)

        # Also trigger drawdown circuit breaker
        risk_manager.monitor_drawdown(8000.0)  # 20% drawdown

        # Both conditions should activate circuit breaker
        assert risk_manager.circuit_breaker_active
        assert risk_manager.consecutive_losses == 5
        assert risk_manager.position_size_reduction_factor == 0.0
