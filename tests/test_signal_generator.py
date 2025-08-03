"""
Unit tests for the SignalGenerator class.

This module contains comprehensive tests for signal generation functionality
including multi-timeframe analysis, entry/exit signals, validation, and prioritization.
"""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pandas as pd
import pytest

from src.models.data_models import Position, TradingSignal
from src.services.data_manager import DataManager
from src.services.signal_generator import SignalGenerator
from src.services.technical_analysis import TechnicalAnalysisEngine, TrendDirection


class TestSignalGenerator:
    """Test cases for SignalGenerator class."""

    @pytest.fixture
    def mock_data_manager(self):
        """Create mock data manager."""
        mock_dm = Mock(spec=DataManager)
        return mock_dm

    @pytest.fixture
    def mock_technical_engine(self):
        """Create mock technical analysis engine."""
        mock_te = Mock(spec=TechnicalAnalysisEngine)
        return mock_te

    @pytest.fixture
    def signal_generator(self, mock_data_manager, mock_technical_engine):
        """Create SignalGenerator instance with mocked dependencies."""
        return SignalGenerator(
            data_manager=mock_data_manager,
            technical_engine=mock_technical_engine,
            trend_timeframe="4h",
            entry_timeframe="1h",
            min_signal_confidence=0.6,
            max_signals_per_symbol=1,
        )

    @pytest.fixture
    def sample_market_data(self):
        """Create sample market data for testing."""
        dates = pd.date_range(start="2024-01-01", periods=100, freq="1h")
        data = pd.DataFrame(
            {
                "open": [50000 + i * 10 for i in range(100)],
                "high": [50100 + i * 10 for i in range(100)],
                "low": [49900 + i * 10 for i in range(100)],
                "close": [50050 + i * 10 for i in range(100)],
                "volume": [1000 + i for i in range(100)],
            },
            index=dates,
        )
        return data

    @pytest.fixture
    def sample_trading_signal(self):
        """Create sample trading signal for testing."""
        return TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Bullish trend with pullback",
            timeframe_analysis={
                "trend_direction": "BULLISH",
                "pullback_strength": 0.02,
                "entry_quality": 0.75,
                "volume_confirmation": True,
            },
        )

    @pytest.fixture
    def sample_position(self):
        """Create sample position for testing."""
        return Position(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=49000.0,
            take_profit=[52000.0, 54000.0],
            entry_time=datetime.now() - timedelta(hours=2),
        )

    def test_init(self, mock_data_manager, mock_technical_engine):
        """Test SignalGenerator initialization."""
        sg = SignalGenerator(
            data_manager=mock_data_manager,
            technical_engine=mock_technical_engine,
            trend_timeframe="1d",
            entry_timeframe="4h",
            min_signal_confidence=0.7,
            max_signals_per_symbol=2,
        )

        assert sg.data_manager == mock_data_manager
        assert sg.technical_engine == mock_technical_engine
        assert sg.trend_timeframe == "1d"
        assert sg.entry_timeframe == "4h"
        assert sg.min_signal_confidence == 0.7
        assert sg.max_signals_per_symbol == 2

    @pytest.mark.asyncio
    async def test_generate_entry_signal_invalid_symbol(self, signal_generator):
        """Test generate_entry_signal with invalid symbol."""
        with pytest.raises(ValueError, match="Symbol must be a non-empty string"):
            await signal_generator.generate_entry_signal("")

        with pytest.raises(ValueError, match="Symbol must be a non-empty string"):
            await signal_generator.generate_entry_signal(None)

    @pytest.mark.asyncio
    async def test_generate_entry_signal_no_data(
        self, signal_generator, mock_data_manager
    ):
        """Test generate_entry_signal when no data is available."""
        mock_data_manager.fetch_historical_data.return_value = pd.DataFrame()

        result = await signal_generator.generate_entry_signal("BTCUSDT")

        assert result is None
        assert mock_data_manager.fetch_historical_data.call_count == 2

    @pytest.mark.asyncio
    async def test_generate_entry_signal_success(
        self,
        signal_generator,
        mock_data_manager,
        mock_technical_engine,
        sample_market_data,
    ):
        """Test successful entry signal generation."""
        # Setup mocks
        mock_data_manager.fetch_historical_data.return_value = sample_market_data

        # Mock trend analysis
        mock_technical_engine.analyze_trend_from_data.return_value = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 50100.0,
            "sma_medium": 50050.0,
            "sma_slow": 50000.0,
        }

        # Mock pullback analysis
        mock_technical_engine.detect_pullback.return_value = {
            "pullback_detected": True,
            "pullback_strength": 0.02,
            "entry_quality": 0.8,
            "volume_confirmation": True,
            "recovery_signs": True,
        }

        # Mock ATR calculation
        atr_series = pd.Series([500.0] * 100, index=sample_market_data.index)
        mock_technical_engine.calculate_atr.return_value = atr_series

        # Mock swing levels
        mock_technical_engine.find_swing_levels.return_value = {
            "swing_high": 51000.0,
            "swing_low": 49000.0,
        }

        # Mock trend strength
        mock_technical_engine.get_trend_strength.return_value = 0.7

        result = await signal_generator.generate_entry_signal("BTCUSDT")

        assert result is not None
        assert isinstance(result, TradingSignal)
        assert result.symbol == "BTCUSDT"
        assert result.direction == "BUY"
        assert result.confidence > 0.6

    @pytest.mark.asyncio
    async def test_generate_entry_signal_no_trend(
        self,
        signal_generator,
        mock_data_manager,
        mock_technical_engine,
        sample_market_data,
    ):
        """Test entry signal generation when no clear trend exists."""
        mock_data_manager.fetch_historical_data.return_value = sample_market_data

        mock_technical_engine.analyze_trend_from_data.return_value = {
            "trend_direction": TrendDirection.NEUTRAL,
            "sma_fast": 50000.0,
            "sma_medium": 50000.0,
            "sma_slow": 50000.0,
        }

        result = await signal_generator.generate_entry_signal("BTCUSDT")

        assert result is None

    @pytest.mark.asyncio
    async def test_generate_entry_signal_no_pullback(
        self,
        signal_generator,
        mock_data_manager,
        mock_technical_engine,
        sample_market_data,
    ):
        """Test entry signal generation when no pullback is detected."""
        mock_data_manager.fetch_historical_data.return_value = sample_market_data

        mock_technical_engine.analyze_trend_from_data.return_value = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 50100.0,
            "sma_medium": 50050.0,
            "sma_slow": 50000.0,
        }

        mock_technical_engine.detect_pullback.return_value = {
            "pullback_detected": False,
            "reason": "No valid pullback detected",
        }

        result = await signal_generator.generate_entry_signal("BTCUSDT")

        assert result is None

    @pytest.mark.asyncio
    async def test_generate_exit_signal_invalid_position(self, signal_generator):
        """Test generate_exit_signal with invalid position."""
        with pytest.raises(ValueError, match="Position must be a Position instance"):
            await signal_generator.generate_exit_signal("not_a_position")

    @pytest.mark.asyncio
    async def test_generate_exit_signal_no_data(
        self, signal_generator, mock_data_manager, sample_position
    ):
        """Test generate_exit_signal when no data is available."""
        mock_data_manager.fetch_historical_data.return_value = pd.DataFrame()

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is None

    @pytest.mark.asyncio
    async def test_generate_exit_signal_stop_loss_hit(
        self, signal_generator, mock_data_manager, sample_position, sample_market_data
    ):
        """Test exit signal generation when stop loss is hit."""
        # Modify market data to show price below stop loss
        exit_data = sample_market_data.copy()
        exit_data["close"] = 48000.0  # Below stop loss of 49000

        mock_data_manager.fetch_historical_data.return_value = exit_data

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is not None
        assert result.direction == "SELL"  # Opposite of original BUY position
        assert "stop_loss" in result.timeframe_analysis["exit_type"]

    @pytest.mark.asyncio
    async def test_generate_exit_signal_take_profit_hit(
        self, signal_generator, mock_data_manager, sample_position, sample_market_data
    ):
        """Test exit signal generation when take profit is hit."""
        # Modify market data to show price above first take profit
        exit_data = sample_market_data.copy()
        exit_data["close"] = 52500.0  # Above first take profit of 52000

        mock_data_manager.fetch_historical_data.return_value = exit_data

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is not None
        assert result.direction == "SELL"
        assert "take_profit" in result.timeframe_analysis["exit_type"]

    @pytest.mark.asyncio
    async def test_generate_exit_signal_trend_reversal(
        self,
        signal_generator,
        mock_data_manager,
        mock_technical_engine,
        sample_position,
        sample_market_data,
    ):
        """Test exit signal generation when trend reverses."""
        # Setup normal price (no stop loss or take profit hit)
        exit_data = sample_market_data.copy()
        exit_data["close"] = 50500.0  # Between entry and targets

        mock_data_manager.fetch_historical_data.return_value = exit_data

        # Mock trend reversal (position is BUY, but trend becomes BEARISH)
        mock_technical_engine.analyze_trend_from_data.return_value = {
            "trend_direction": TrendDirection.BEARISH,
        }

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is not None
        assert result.direction == "SELL"
        assert "trend_reversal" in result.timeframe_analysis["exit_type"]

    @pytest.mark.asyncio
    async def test_generate_exit_signal_no_exit_conditions(
        self,
        signal_generator,
        mock_data_manager,
        mock_technical_engine,
        sample_position,
        sample_market_data,
    ):
        """Test exit signal generation when no exit conditions are met."""
        # Setup normal price
        exit_data = sample_market_data.copy()
        exit_data["close"] = 50500.0

        mock_data_manager.fetch_historical_data.return_value = exit_data

        # Mock no trend reversal
        mock_technical_engine.analyze_trend_from_data.return_value = {
            "trend_direction": TrendDirection.BULLISH,  # Same as position direction
        }

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is None

    def test_validate_signal_strength(self, signal_generator, sample_trading_signal):
        """Test signal strength validation."""
        # Test with valid signal
        strength = signal_generator.validate_signal_strength(sample_trading_signal)
        assert 0 <= strength <= 1
        assert strength > 0.5  # Should be reasonably strong

        # Test with invalid input
        strength = signal_generator.validate_signal_strength("not_a_signal")
        assert strength == 0.0

    def test_filter_signals_empty_list(self, signal_generator):
        """Test filtering empty signal list."""
        result = signal_generator.filter_signals([])
        assert result == []

    def test_filter_signals_by_confidence(self, signal_generator):
        """Test filtering signals by minimum confidence."""
        # Create signals with different confidence levels
        high_confidence_signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0],
            position_size=0.1,
            confidence=0.8,  # Above threshold
            timestamp=datetime.now(),
            reason="High confidence signal",
        )

        low_confidence_signal = TradingSignal(
            symbol="ETHUSDT",
            direction="BUY",
            entry_price=3000.0,
            stop_loss=2900.0,
            take_profit=[3200.0],
            position_size=0.1,
            confidence=0.4,  # Below threshold
            timestamp=datetime.now(),
            reason="Low confidence signal",
        )

        signals = [high_confidence_signal, low_confidence_signal]
        result = signal_generator.filter_signals(signals)

        assert len(result) == 1
        assert result[0].symbol == "BTCUSDT"
        assert result[0].confidence == 0.8

    def test_prioritize_signals_success(self, signal_generator):
        """Test successful signal prioritization."""
        # Create signals with different characteristics
        signal1 = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0],
            position_size=0.1,
            confidence=0.7,
            timestamp=datetime.now(),
            reason="Signal 1",
            timeframe_analysis={
                "entry_quality": 0.6,
                "pullback_strength": 0.02,
                "volume_confirmation": False,
            },
        )

        signal2 = TradingSignal(
            symbol="ETHUSDT",
            direction="BUY",
            entry_price=3000.0,
            stop_loss=2900.0,
            take_profit=[3200.0],
            position_size=0.1,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Signal 2",
            timeframe_analysis={
                "entry_quality": 0.9,
                "pullback_strength": 0.03,
                "volume_confirmation": True,
            },
        )

        signals = [signal1, signal2]
        result = signal_generator.prioritize_signals(signals)

        assert len(result) == 2
        # Signal 2 should have higher priority due to better metrics
        assert result[0].symbol == "ETHUSDT"
        assert result[1].symbol == "BTCUSDT"

    def test_create_exit_signal(self, signal_generator, sample_position):
        """Test exit signal creation."""
        exit_price = 52000.0
        exit_type = "take_profit"
        reason = "Take profit 1 triggered"

        exit_signal = signal_generator._create_exit_signal(
            sample_position, exit_price, exit_type, reason
        )

        assert exit_signal.symbol == sample_position.symbol
        assert exit_signal.direction == "SELL"  # Opposite of BUY position
        assert exit_signal.entry_price == exit_price
        assert exit_signal.confidence == 1.0
        assert exit_signal.reason == reason
        assert exit_signal.timeframe_analysis["exit_type"] == exit_type

    @pytest.mark.asyncio
    async def test_error_handling_in_generate_entry_signal(
        self, signal_generator, mock_data_manager
    ):
        """Test error handling in generate_entry_signal."""
        # Mock data manager to raise exception
        mock_data_manager.fetch_historical_data.side_effect = Exception("API Error")

        result = await signal_generator.generate_entry_signal("BTCUSDT")

        assert result is None

    @pytest.mark.asyncio
    async def test_error_handling_in_generate_exit_signal(
        self, signal_generator, mock_data_manager, sample_position
    ):
        """Test error handling in generate_exit_signal."""
        # Mock data manager to raise exception
        mock_data_manager.fetch_historical_data.side_effect = Exception("API Error")

        result = await signal_generator.generate_exit_signal(sample_position)

        assert result is None

    def test_signal_quality_scoring_system(self, signal_generator):
        """Test the signal quality scoring system."""
        # Create signals with different quality characteristics
        high_quality_signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.9,
            timestamp=datetime.now(),
            reason="High quality signal",
            timeframe_analysis={
                "entry_quality": 0.95,
                "pullback_strength": 0.04,
                "volume_confirmation": True,
                "trend_alignment": 0.9,
                "pullback_quality": 0.85,
            },
        )

        medium_quality_signal = TradingSignal(
            symbol="ETHUSDT",
            direction="BUY",
            entry_price=3000.0,
            stop_loss=2900.0,
            take_profit=[3200.0, 3400.0],
            position_size=0.1,
            confidence=0.7,
            timestamp=datetime.now(),
            reason="Medium quality signal",
            timeframe_analysis={
                "entry_quality": 0.6,
                "pullback_strength": 0.02,
                "volume_confirmation": False,
                "trend_alignment": 0.6,
                "pullback_quality": 0.5,
            },
        )

        low_quality_signal = TradingSignal(
            symbol="BNBUSDT",
            direction="BUY",
            entry_price=400.0,
            stop_loss=390.0,
            take_profit=[420.0, 440.0],
            position_size=0.1,
            confidence=0.5,
            timestamp=datetime.now(),
            reason="Low quality signal",
            timeframe_analysis={
                "entry_quality": 0.3,
                "pullback_strength": 0.01,
                "volume_confirmation": False,
                "trend_alignment": 0.3,
                "pullback_quality": 0.2,
            },
        )

        # Test signal strength validation
        high_strength = signal_generator.validate_signal_strength(high_quality_signal)
        medium_strength = signal_generator.validate_signal_strength(
            medium_quality_signal
        )
        low_strength = signal_generator.validate_signal_strength(low_quality_signal)

        # High quality signal should have highest strength
        assert high_strength > medium_strength > low_strength
        assert high_strength > 0.8
        assert medium_strength > 0.5
        assert low_strength < 0.7

        # Test prioritization
        signals = [low_quality_signal, high_quality_signal, medium_quality_signal]
        prioritized = signal_generator.prioritize_signals(signals)

        # Should be ordered by priority (high, medium, low)
        assert prioritized[0].symbol == "BTCUSDT"  # High quality
        assert prioritized[1].symbol == "ETHUSDT"  # Medium quality
        assert prioritized[2].symbol == "BNBUSDT"  # Low quality

        # Test filtering by confidence
        signal_generator.min_signal_confidence = 0.6
        filtered = signal_generator.filter_signals(signals)

        # Should filter out low quality signal (confidence 0.5 < 0.6)
        assert len(filtered) == 2
        assert all(signal.confidence >= 0.6 for signal in filtered)

    def test_multiple_signals_per_symbol_handling(self, signal_generator):
        """Test handling of multiple signals per symbol."""
        # Create multiple signals for the same symbol with different qualities
        signal1 = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0],
            position_size=0.1,
            confidence=0.9,
            timestamp=datetime.now(),
            reason="High confidence signal",
        )

        signal2 = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50100.0,
            stop_loss=49100.0,
            take_profit=[52100.0],
            position_size=0.1,
            confidence=0.7,
            timestamp=datetime.now(),
            reason="Medium confidence signal",
        )

        signal3 = TradingSignal(
            symbol="ETHUSDT",
            direction="BUY",
            entry_price=3000.0,
            stop_loss=2900.0,
            take_profit=[3200.0],
            position_size=0.1,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="Different symbol signal",
        )

        signals = [signal1, signal2, signal3]

        # Test with max_signals_per_symbol = 1
        signal_generator.max_signals_per_symbol = 1
        filtered = signal_generator.filter_signals(signals)

        # Should get 2 signals (1 for BTCUSDT, 1 for ETHUSDT)
        assert len(filtered) == 2

        # Should select the highest confidence signal for BTCUSDT
        btc_signals = [s for s in filtered if s.symbol == "BTCUSDT"]
        assert len(btc_signals) == 1
        assert btc_signals[0].confidence == 0.9  # signal1

        # Test with max_signals_per_symbol = 2
        signal_generator.max_signals_per_symbol = 2
        filtered = signal_generator.filter_signals(signals)

        # Should get 3 signals (2 for BTCUSDT, 1 for ETHUSDT)
        assert len(filtered) == 3

        btc_signals = [s for s in filtered if s.symbol == "BTCUSDT"]
        assert len(btc_signals) == 2
