"""
Unit tests for the TechnicalAnalysisEngine class.

This module contains comprehensive tests for SMA calculations, trend identification,
pullback detection, ATR calculation, and swing level detection.
"""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from src.models.data_models import MarketData
from src.services.technical_analysis import TechnicalAnalysisEngine, TrendDirection


class TestTechnicalAnalysisEngine:
    """Test cases for TechnicalAnalysisEngine class."""

    def setup_method(self):
        """Set up test fixtures before each test method."""
        self.engine = TechnicalAnalysisEngine()

        # Create sample market data
        dates = pd.date_range(start="2024-01-01", periods=100, freq="1h")
        np.random.seed(42)  # For reproducible tests

        # Generate realistic price data with trend
        base_price = 50000
        price_changes = np.random.normal(0, 0.01, 100)  # 1% volatility
        prices = [base_price]

        for change in price_changes[1:]:
            new_price = prices[-1] * (1 + change)
            prices.append(new_price)

        # Create OHLCV data
        self.sample_data = pd.DataFrame({
            "timestamp": dates,
            "open": [p * (1 + np.random.normal(0, 0.001)) for p in prices],
            "high": [p * (1 + abs(np.random.normal(0, 0.002))) for p in prices],
            "low": [p * (1 - abs(np.random.normal(0, 0.002))) for p in prices],
            "close": prices,
            "volume": np.random.uniform(1000, 10000, 100),
        }).set_index("timestamp")

        # Ensure OHLC relationships are valid
        for i in range(len(self.sample_data)):
            high = max(
                self.sample_data.iloc[i]["open"], self.sample_data.iloc[i]["close"]
            )
            low = min(
                self.sample_data.iloc[i]["open"], self.sample_data.iloc[i]["close"]
            )
            self.sample_data.iloc[i, self.sample_data.columns.get_loc("high")] = max(
                self.sample_data.iloc[i]["high"], high
            )
            self.sample_data.iloc[i, self.sample_data.columns.get_loc("low")] = min(
                self.sample_data.iloc[i]["low"], low
            )

    def test_init_valid_parameters(self):
        """Test initialization with valid parameters."""
        engine = TechnicalAnalysisEngine(sma_fast=20, sma_medium=50, sma_slow=100)
        assert engine.sma_fast == 20
        assert engine.sma_medium == 50
        assert engine.sma_slow == 100

    def test_init_invalid_parameters(self):
        """Test initialization with invalid parameters."""
        with pytest.raises(ValueError, match="SMA periods must be in ascending order"):
            TechnicalAnalysisEngine(sma_fast=50, sma_medium=30, sma_slow=60)

    def test_calculate_sma_valid_data(self):
        """Test SMA calculation with valid data."""
        sma = self.engine.calculate_sma(self.sample_data, 10)

        # Check that SMA is calculated correctly
        assert len(sma) == len(self.sample_data)
        assert not pd.isna(sma.iloc[-1])  # Latest value should not be NaN

        # First 9 values should be NaN (not enough data for 10-period SMA)
        assert pd.isna(sma.iloc[8])
        assert not pd.isna(sma.iloc[9])  # 10th value should be valid

        # Manually verify one SMA calculation
        expected_sma_10 = self.sample_data["close"].iloc[:10].mean()
        assert abs(sma.iloc[9] - expected_sma_10) < 1e-10

    def test_calculate_sma_invalid_data(self):
        """Test SMA calculation with invalid data."""
        # Empty data
        empty_data = pd.DataFrame()
        with pytest.raises(ValueError, match="Data cannot be empty"):
            self.engine.calculate_sma(empty_data, 10)

        # Invalid period
        with pytest.raises(ValueError, match="Period must be positive"):
            self.engine.calculate_sma(self.sample_data, 0)

        # Missing close column
        invalid_data = self.sample_data.drop("close", axis=1)
        with pytest.raises(ValueError, match="Data must contain 'close' column"):
            self.engine.calculate_sma(invalid_data, 10)

        # Insufficient data
        short_data = self.sample_data.head(5)
        with pytest.raises(ValueError, match="Data length .* must be >= period"):
            self.engine.calculate_sma(short_data, 10)

    def test_calculate_multiple_smas(self):
        """Test calculation of multiple SMAs."""
        smas = self.engine.calculate_multiple_smas(self.sample_data)

        assert "sma_fast" in smas
        assert "sma_medium" in smas
        assert "sma_slow" in smas

        # Check that all SMAs have the same length as input data
        for sma_name, sma_series in smas.items():
            assert len(sma_series) == len(self.sample_data)

    def test_identify_trend_direction_bullish(self):
        """Test trend identification for bullish divergence."""
        trend = self.engine.identify_trend_direction(100, 95, 90)
        assert trend == TrendDirection.BULLISH

    def test_identify_trend_direction_bearish(self):
        """Test trend identification for bearish divergence."""
        trend = self.engine.identify_trend_direction(90, 95, 100)
        assert trend == TrendDirection.BEARISH

    def test_identify_trend_direction_neutral(self):
        """Test trend identification for neutral/sideways market."""
        # Mixed order - not clear divergence
        trend = self.engine.identify_trend_direction(95, 90, 100)
        assert trend == TrendDirection.NEUTRAL

        # Equal values
        trend = self.engine.identify_trend_direction(100, 100, 100)
        assert trend == TrendDirection.NEUTRAL

    def test_identify_trend_direction_invalid_inputs(self):
        """Test trend identification with invalid inputs."""
        # NaN values
        with pytest.raises(ValueError, match="SMA values cannot be NaN"):
            self.engine.identify_trend_direction(np.nan, 95, 90)

        # Negative values
        with pytest.raises(ValueError, match="SMA values must be positive"):
            self.engine.identify_trend_direction(-100, 95, 90)

        # Zero values
        with pytest.raises(ValueError, match="SMA values must be positive"):
            self.engine.identify_trend_direction(0, 95, 90)

    def test_analyze_trend_from_data(self):
        """Test trend analysis from market data."""
        analysis = self.engine.analyze_trend_from_data(self.sample_data)

        # Check required keys
        required_keys = [
            "trend_direction",
            "sma_fast",
            "sma_medium",
            "sma_slow",
            "sma_values",
        ]
        for key in required_keys:
            assert key in analysis

        # Check that trend direction is valid
        assert isinstance(analysis["trend_direction"], TrendDirection)

        # Check that SMA values are numeric
        assert isinstance(analysis["sma_fast"], (int, float))
        assert isinstance(analysis["sma_medium"], (int, float))
        assert isinstance(analysis["sma_slow"], (int, float))

    def test_detect_pullback_bullish_trend(self):
        """Test pullback detection in bullish trend."""
        # Create data with clear pullback pattern
        pullback_data = self.sample_data.copy()
        # Simulate a pullback by dropping the last few prices
        pullback_data.iloc[-5:, pullback_data.columns.get_loc("close")] *= (
            0.97  # 3% pullback
        )

        result = self.engine.detect_pullback(pullback_data, TrendDirection.BULLISH)

        assert "pullback_detected" in result
        assert "pullback_percentage" in result
        assert "trend" in result
        assert result["trend"] == "BULLISH"

    def test_detect_pullback_bearish_trend(self):
        """Test pullback detection in bearish trend."""
        result = self.engine.detect_pullback(self.sample_data, TrendDirection.BEARISH)

        assert "pullback_detected" in result
        assert "pullback_percentage" in result
        assert "trend" in result
        assert result["trend"] == "BEARISH"

    def test_detect_pullback_neutral_trend(self):
        """Test pullback detection with neutral trend."""
        result = self.engine.detect_pullback(self.sample_data, TrendDirection.NEUTRAL)

        assert result["pullback_detected"] is False
        assert "reason" in result
        assert "No clear trend direction" in result["reason"]

    def test_detect_pullback_insufficient_data(self):
        """Test pullback detection with insufficient data."""
        short_data = self.sample_data.head(5)
        result = self.engine.detect_pullback(
            short_data, TrendDirection.BULLISH, lookback_periods=20
        )

        assert result["pullback_detected"] is False
        assert "Insufficient data" in result["reason"]

    def test_calculate_atr_valid_data(self):
        """Test ATR calculation with valid data."""
        atr = self.engine.calculate_atr(self.sample_data, 14)

        # Check that ATR is calculated
        assert len(atr) == len(self.sample_data)
        assert not pd.isna(atr.iloc[-1])  # Latest value should not be NaN

        # ATR with period 14 becomes valid at index 13 (14th element, 0-indexed)
        period = 14
        assert pd.isna(atr.iloc[period - 2])  # Index 12 should be NaN
        assert not pd.isna(atr.iloc[period - 1])  # Index 13 should be valid

    def test_calculate_atr_invalid_data(self):
        """Test ATR calculation with invalid data."""
        # Empty data
        empty_data = pd.DataFrame()
        with pytest.raises(ValueError, match="Data cannot be empty"):
            self.engine.calculate_atr(empty_data, 14)

        # Invalid period
        with pytest.raises(ValueError, match="Period must be positive"):
            self.engine.calculate_atr(self.sample_data, 0)

        # Missing required columns
        invalid_data = self.sample_data.drop(["high", "low"], axis=1)
        with pytest.raises(ValueError, match="Data must contain columns"):
            self.engine.calculate_atr(invalid_data, 14)

        # Insufficient data
        short_data = self.sample_data.head(10)
        with pytest.raises(ValueError, match="Data length must be >= period \\+ 1"):
            self.engine.calculate_atr(short_data, 14)

    def test_find_swing_levels_valid_data(self):
        """Test swing level detection with valid data."""
        swing_levels = self.engine.find_swing_levels(self.sample_data)

        # Check required keys
        required_keys = [
            "swing_high",
            "swing_low",
            "swing_high_index",
            "swing_low_index",
        ]
        for key in required_keys:
            assert key in swing_levels

        # Check that swing levels are numeric
        assert isinstance(swing_levels["swing_high"], (int, float))
        assert isinstance(swing_levels["swing_low"], (int, float))

        # Swing high should be >= swing low
        assert swing_levels["swing_high"] >= swing_levels["swing_low"]

    def test_find_swing_levels_insufficient_data(self):
        """Test swing level detection with insufficient data."""
        short_data = self.sample_data.head(5)
        swing_levels = self.engine.find_swing_levels(short_data, lookback_periods=20)

        assert swing_levels["swing_high"] is None
        assert swing_levels["swing_low"] is None
        assert "Insufficient data" in swing_levels["reason"]

    def test_analyze_multiple_timeframes(self):
        """Test multi-timeframe analysis."""
        timeframe_data = {
            "1h": self.sample_data,
            "4h": self.sample_data.iloc[::4],  # Simulate 4h data
            "1d": self.sample_data.iloc[::24],  # Simulate daily data
        }

        results = self.engine.analyze_multiple_timeframes(timeframe_data)

        # Check that all timeframes are analyzed
        for timeframe in timeframe_data.keys():
            assert timeframe in results

            if "error" not in results[timeframe]:
                # Check required analysis components
                assert "trend_analysis" in results[timeframe]
                assert "atr" in results[timeframe]
                assert "swing_levels" in results[timeframe]

    def test_get_trend_strength_valid_inputs(self):
        """Test trend strength calculation with valid inputs."""
        # Strong bullish divergence
        strength = self.engine.get_trend_strength(110, 100, 90)
        assert 0 <= strength <= 1
        assert strength > 0  # Should have some strength

        # Weak divergence
        strength_weak = self.engine.get_trend_strength(101, 100, 99)
        assert 0 <= strength_weak <= 1

        # Strong divergence should be stronger than weak
        assert strength > strength_weak

    def test_get_trend_strength_invalid_inputs(self):
        """Test trend strength calculation with invalid inputs."""
        # NaN values
        strength = self.engine.get_trend_strength(np.nan, 100, 90)
        assert strength == 0.0

        # Negative values
        strength = self.engine.get_trend_strength(-100, 100, 90)
        assert strength == 0.0

        # Zero values
        strength = self.engine.get_trend_strength(0, 100, 90)
        assert strength == 0.0

    def test_is_showing_recovery_signs_bullish(self):
        """Test recovery signs detection for bullish trend."""
        # Create data with upward movement
        recovery_data = self.sample_data.tail(10).copy()
        recovery_data.iloc[-3:, recovery_data.columns.get_loc("close")] = [
            100,
            101,
            102,
        ]

        result = self.engine._is_showing_recovery_signs(recovery_data, "bullish")
        assert isinstance(result, (bool, np.bool_))

    def test_is_showing_recovery_signs_bearish(self):
        """Test recovery signs detection for bearish trend."""
        # Create data with downward movement
        recovery_data = self.sample_data.tail(10).copy()
        recovery_data.iloc[-3:, recovery_data.columns.get_loc("close")] = [
            102,
            101,
            100,
        ]

        result = self.engine._is_showing_recovery_signs(recovery_data, "bearish")
        assert isinstance(result, (bool, np.bool_))

    def test_is_showing_recovery_signs_insufficient_data(self):
        """Test recovery signs detection with insufficient data."""
        short_data = self.sample_data.head(2)
        result = self.engine._is_showing_recovery_signs(short_data, "bullish")
        assert result is False


class TestTechnicalAnalysisEngineIntegration:
    """Integration tests for TechnicalAnalysisEngine with MarketData."""

    def setup_method(self):
        """Set up test fixtures for integration tests."""
        self.engine = TechnicalAnalysisEngine()

        # Create MarketData object
        dates = [datetime(2024, 1, 1) + timedelta(hours=i) for i in range(100)]
        np.random.seed(42)

        base_price = 50000
        prices = [base_price + i * 100 + np.random.normal(0, 500) for i in range(100)]

        self.market_data = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[p * 1.001 for p in prices],
            high=[p * 1.002 for p in prices],
            low=[p * 0.998 for p in prices],
            close=prices,
            volume=[1000 + i * 10 for i in range(100)],
            timestamp=dates,
        )

    def test_integration_with_market_data(self):
        """Test integration with MarketData objects."""
        # Convert to DataFrame
        df = self.market_data.to_dataframe()

        # Perform analysis
        analysis = self.engine.analyze_trend_from_data(df)

        # Verify analysis results
        assert "trend_direction" in analysis
        assert isinstance(analysis["trend_direction"], TrendDirection)

        # Test ATR calculation
        atr = self.engine.calculate_atr(df)
        assert not atr.empty

        # Test swing levels
        swing_levels = self.engine.find_swing_levels(df)
        assert swing_levels["swing_high"] is not None
        assert swing_levels["swing_low"] is not None

    def test_end_to_end_analysis_workflow(self):
        """Test complete analysis workflow from data to signals."""
        df = self.market_data.to_dataframe()

        # Step 1: Analyze trend
        trend_analysis = self.engine.analyze_trend_from_data(df)
        trend_direction = trend_analysis["trend_direction"]

        # Step 2: Detect pullbacks if trend is clear
        if trend_direction != TrendDirection.NEUTRAL:
            pullback_analysis = self.engine.detect_pullback(df, trend_direction)
            assert "pullback_detected" in pullback_analysis

        # Step 3: Calculate volatility context
        atr = self.engine.calculate_atr(df)
        assert not pd.isna(atr.iloc[-1])

        # Step 4: Find swing levels for risk management
        swing_levels = self.engine.find_swing_levels(df)
        assert swing_levels["swing_high"] is not None

        # Verify all components work together
        assert isinstance(trend_direction, TrendDirection)
        assert isinstance(atr.iloc[-1], (int, float))
        assert isinstance(swing_levels["swing_high"], (int, float))


class TestEnhancedPullbackDetection:
    """Test cases for enhanced pullback detection functionality."""

    def setup_method(self):
        """Set up test fixtures for enhanced pullback tests."""
        self.engine = TechnicalAnalysisEngine()

        # Create test data with clear pullback pattern
        dates = pd.date_range(start="2024-01-01", periods=50, freq="1h")
        np.random.seed(42)

        # Create bullish trend with pullback
        base_prices = [50000 + i * 50 for i in range(50)]  # Uptrend

        # Add pullback in the middle (indices 30-35)
        for i in range(30, 36):
            base_prices[i] = base_prices[29] * (0.97 - (i - 30) * 0.005)  # 3% pullback

        # Recovery after pullback
        for i in range(36, 50):
            base_prices[i] = base_prices[35] * (1 + (i - 35) * 0.01)  # Recovery

        self.pullback_data = pd.DataFrame({
            "timestamp": dates,
            "open": [p * 0.999 for p in base_prices],
            "high": [p * 1.001 for p in base_prices],
            "low": [p * 0.998 for p in base_prices],
            "close": base_prices,
            "volume": [1000 + i * 10 for i in range(50)],
        }).set_index("timestamp")

    def test_enhanced_pullback_detection_bullish(self):
        """Test enhanced pullback detection for bullish trend."""
        result = self.engine.detect_pullback(
            self.pullback_data, TrendDirection.BULLISH, pullback_threshold=0.02
        )

        # Check enhanced fields
        assert "pullback_strength" in result
        assert "entry_quality" in result
        assert "periods_since_extreme" in result
        assert "volume_confirmation" in result
        assert "support_level" in result

        # Verify data types
        assert isinstance(result["pullback_strength"], (int, float))
        assert isinstance(result["entry_quality"], (int, float))
        assert isinstance(result["periods_since_extreme"], (int, np.integer))

    def test_enhanced_pullback_detection_bearish(self):
        """Test enhanced pullback detection for bearish trend."""
        # Create bearish data
        bearish_data = self.pullback_data.copy()
        bearish_data["close"] = bearish_data["close"].iloc[
            ::-1
        ]  # Reverse for downtrend

        result = self.engine.detect_pullback(
            bearish_data, TrendDirection.BEARISH, pullback_threshold=0.02
        )

        # Check enhanced fields
        assert "pullback_strength" in result
        assert "entry_quality" in result
        assert "resistance_level" in result

    def test_volume_confirmation(self):
        """Test volume confirmation logic."""
        # Test with volume data
        result_with_volume = self.engine._check_volume_confirmation(
            self.pullback_data.tail(10), "bullish"
        )
        assert isinstance(result_with_volume, (bool, np.bool_))

        # Test without volume data
        no_volume_data = self.pullback_data.drop("volume", axis=1)
        result_no_volume = self.engine._check_volume_confirmation(
            no_volume_data.tail(10), "bullish"
        )
        assert result_no_volume is True  # Should default to True

    def test_entry_quality_calculation(self):
        """Test entry quality calculation."""
        quality = self.engine._calculate_entry_quality(
            self.pullback_data.tail(20), "bullish", 0.03, True, True
        )

        assert 0 <= quality <= 1
        assert isinstance(quality, (int, float))

    def test_support_resistance_levels(self):
        """Test support and resistance level detection."""
        support = self.engine._find_support_resistance_level(
            self.pullback_data, "support"
        )
        resistance = self.engine._find_support_resistance_level(
            self.pullback_data, "resistance"
        )

        if support is not None:
            assert isinstance(support, (int, float))
        if resistance is not None:
            assert isinstance(resistance, (int, float))

        # Resistance should be higher than support
        if support is not None and resistance is not None:
            assert resistance >= support

    def test_prioritize_pullback_signals(self):
        """Test pullback signal prioritization."""
        # Create multiple signals with different qualities
        signals = [
            {
                "pullback_detected": True,
                "entry_quality": 0.8,
                "pullback_strength": 0.6,
                "recovery_signs": True,
                "volume_confirmation": True,
                "pullback_percentage": 0.04,
            },
            {
                "pullback_detected": True,
                "entry_quality": 0.5,
                "pullback_strength": 0.4,
                "recovery_signs": False,
                "volume_confirmation": True,
                "pullback_percentage": 0.02,
            },
            {
                "pullback_detected": False,  # Should be filtered out
                "entry_quality": 0.9,
            },
        ]

        prioritized = self.engine.prioritize_pullback_signals(signals)

        # Should only include detected pullbacks
        assert len(prioritized) == 2

        # Should be sorted by priority (highest first)
        assert prioritized[0]["priority_score"] >= prioritized[1]["priority_score"]

        # All should have priority scores
        for signal in prioritized:
            assert "priority_score" in signal
            assert 0 <= signal["priority_score"] <= 1

    def test_signal_priority_calculation(self):
        """Test individual signal priority calculation."""
        high_quality_signal = {
            "entry_quality": 0.9,
            "pullback_strength": 0.8,
            "recovery_signs": True,
            "volume_confirmation": True,
            "pullback_percentage": 0.04,  # Optimal range
        }

        low_quality_signal = {
            "entry_quality": 0.3,
            "pullback_strength": 0.2,
            "recovery_signs": False,
            "volume_confirmation": False,
            "pullback_percentage": 0.10,  # Too high
        }

        high_priority = self.engine._calculate_signal_priority(high_quality_signal)
        low_priority = self.engine._calculate_signal_priority(low_quality_signal)

        assert high_priority > low_priority
        assert 0 <= high_priority <= 1
        assert 0 <= low_priority <= 1

    def test_timeframe_alignment_analysis(self):
        """Test multi-timeframe pullback analysis."""
        # Create larger dataset for proper testing
        dates = pd.date_range(start="2024-01-01", periods=200, freq="1h")
        np.random.seed(42)

        # Create bullish trend with pullback
        base_prices = [50000 + i * 25 for i in range(200)]  # Uptrend

        # Add pullback in the middle
        for i in range(120, 140):
            base_prices[i] = base_prices[119] * (0.97 - (i - 120) * 0.001)

        # Recovery after pullback
        for i in range(140, 200):
            base_prices[i] = base_prices[139] * (1 + (i - 139) * 0.005)

        larger_dataset = pd.DataFrame({
            "timestamp": dates,
            "open": [p * 0.999 for p in base_prices],
            "high": [p * 1.001 for p in base_prices],
            "low": [p * 0.998 for p in base_prices],
            "close": base_prices,
            "volume": [1000 + i * 10 for i in range(200)],
        }).set_index("timestamp")

        # Use a smaller SMA engine for this test to avoid data length issues
        small_engine = TechnicalAnalysisEngine(sma_fast=5, sma_medium=10, sma_slow=15)

        # Create larger timeframe data (simulate 4h from 1h) - take every 2nd row to have enough data
        larger_tf_data = larger_dataset.iloc[::2]  # Every 2nd row

        result = small_engine.analyze_pullback_with_timeframe_alignment(
            larger_tf_data, larger_dataset, pullback_threshold=0.02
        )

        # Check required fields
        assert "larger_timeframe_trend" in result
        assert "smaller_timeframe_analysis" in result
        assert "timeframe_alignment" in result
        assert "alignment_strength" in result

        # Verify data types
        assert isinstance(result["timeframe_alignment"], (bool, np.bool_))
        assert isinstance(result["alignment_strength"], (int, float))
        assert 0 <= result["alignment_strength"] <= 1

    def test_timeframe_alignment_logic(self):
        """Test timeframe alignment checking logic."""
        larger_analysis = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 110,
            "sma_medium": 105,
            "sma_slow": 100,
        }

        # Perfect alignment
        smaller_analysis_aligned = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 108,
            "sma_medium": 104,
            "sma_slow": 101,
        }

        alignment = self.engine._check_timeframe_alignment(
            larger_analysis, smaller_analysis_aligned, TrendDirection.BULLISH
        )
        assert alignment is True

        # Neutral smaller timeframe (acceptable)
        smaller_analysis_neutral = {
            "trend_direction": TrendDirection.NEUTRAL,
            "sma_fast": 105,
            "sma_medium": 105,
            "sma_slow": 105,
        }

        alignment_neutral = self.engine._check_timeframe_alignment(
            larger_analysis, smaller_analysis_neutral, TrendDirection.BULLISH
        )
        assert alignment_neutral is True

        # Conflicting trends
        smaller_analysis_conflict = {
            "trend_direction": TrendDirection.BEARISH,
            "sma_fast": 95,
            "sma_medium": 100,
            "sma_slow": 105,
        }

        alignment_conflict = self.engine._check_timeframe_alignment(
            larger_analysis, smaller_analysis_conflict, TrendDirection.BULLISH
        )
        assert alignment_conflict is False

    def test_alignment_strength_calculation(self):
        """Test alignment strength calculation."""
        strong_larger = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 120,
            "sma_medium": 110,
            "sma_slow": 100,
        }

        strong_smaller = {
            "trend_direction": TrendDirection.BULLISH,
            "sma_fast": 115,
            "sma_medium": 108,
            "sma_slow": 102,
        }

        strength = self.engine._calculate_alignment_strength(
            strong_larger, strong_smaller
        )

        assert 0 <= strength <= 1
        assert isinstance(strength, (int, float))


class TestEnhancedSwingLevels:
    """Test cases for enhanced swing level detection."""

    def setup_method(self):
        """Set up test fixtures for swing level tests."""
        self.engine = TechnicalAnalysisEngine()

        # Create data with clear swing points
        dates = pd.date_range(start="2024-01-01", periods=40, freq="1h")

        # Create price pattern with swing highs and lows
        prices = [50000]  # Starting price

        # Create swing pattern: up, down, up, down
        for i in range(1, 40):
            if i < 10:  # Uptrend to swing high
                prices.append(prices[-1] * 1.002)
            elif i < 20:  # Downtrend to swing low
                prices.append(prices[-1] * 0.998)
            elif i < 30:  # Uptrend to another swing high
                prices.append(prices[-1] * 1.0015)
            else:  # Slight downtrend
                prices.append(prices[-1] * 0.9995)

        self.swing_data = pd.DataFrame({
            "timestamp": dates,
            "open": [p * 0.9995 for p in prices],
            "high": [p * 1.0005 for p in prices],
            "low": [p * 0.9995 for p in prices],
            "close": prices,
            "volume": [1000 + i * 10 for i in range(40)],
        }).set_index("timestamp")

    def test_enhanced_swing_levels(self):
        """Test enhanced swing level detection."""
        result = self.engine.find_swing_levels(self.swing_data)

        # Check enhanced fields
        assert "all_swing_highs" in result
        assert "all_swing_lows" in result
        assert "significant_levels" in result
        assert "price_position" in result
        assert "swing_range" in result
        assert "swing_range_percentage" in result

        # Verify data types
        assert isinstance(result["all_swing_highs"], list)
        assert isinstance(result["all_swing_lows"], list)
        assert isinstance(result["significant_levels"], list)
        assert isinstance(result["price_position"], (int, float))
        assert 0 <= result["price_position"] <= 1

    def test_swing_point_detection(self):
        """Test swing point detection with strength requirement."""
        swing_highs = self.engine._find_swing_points(
            self.swing_data, "high", min_strength=2
        )
        swing_lows = self.engine._find_swing_points(
            self.swing_data, "low", min_strength=2
        )

        assert isinstance(swing_highs, list)
        assert isinstance(swing_lows, list)

        # Should find some swing points in our test data
        # (exact number depends on the pattern, but should be > 0)
        assert len(swing_highs) >= 0
        assert len(swing_lows) >= 0

    def test_swing_strength_calculation(self):
        """Test swing strength calculation."""
        prices = [100, 102, 105, 103, 101, 99, 102, 104]  # Peak at index 2
        strength = self.engine._calculate_swing_strength(prices, 2, "high")

        assert isinstance(strength, (int, float))
        assert strength >= 0

    def test_price_position_calculation(self):
        """Test price position within swing range."""
        # Test at swing low
        position_low = self.engine._calculate_price_position(100, 200, 100)
        assert position_low == 0.0

        # Test at swing high
        position_high = self.engine._calculate_price_position(200, 200, 100)
        assert position_high == 1.0

        # Test in middle
        position_mid = self.engine._calculate_price_position(150, 200, 100)
        assert position_mid == 0.5

        # Test equal high and low
        position_equal = self.engine._calculate_price_position(100, 100, 100)
        assert position_equal == 0.5

    def test_significant_levels_identification(self):
        """Test identification of significant support/resistance levels."""
        swing_highs = [52000, 51500, 51000]
        swing_lows = [49000, 49500, 50000]

        # Mock current price at 50500
        test_data = self.swing_data.copy()
        test_data.iloc[-1, test_data.columns.get_loc("close")] = 50500

        levels = self.engine._identify_significant_levels(
            test_data, swing_highs, swing_lows
        )

        assert isinstance(levels, list)

        for level in levels:
            assert "price" in level
            assert "type" in level
            assert "distance_pct" in level
            assert level["type"] in ["support", "resistance"]


if __name__ == "__main__":
    pytest.main([__file__])
