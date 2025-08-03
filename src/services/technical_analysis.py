"""
Technical Analysis Engine for the SMA divergence trading system.

This module provides technical analysis capabilities including SMA calculations,
trend identification, pullback detection, and additional technical indicators.
"""

from enum import Enum
from typing import Dict

import pandas as pd


class TrendDirection(Enum):
    """Enumeration for trend directions."""

    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


class TechnicalAnalysisEngine:
    """
    Technical analysis engine for calculating indicators and identifying patterns.

    This class provides methods for:
    - SMA calculations and trend identification
    - Pullback detection
    - ATR calculation for volatility measurement
    - Swing high/low detection for stop-loss placement
    """

    def __init__(self, sma_fast: int = 30, sma_medium: int = 45, sma_slow: int = 60):
        """
        Initialize the technical analysis engine.

        Args:
            sma_fast: Period for fast SMA (default: 30)
            sma_medium: Period for medium SMA (default: 45)
            sma_slow: Period for slow SMA (default: 60)
        """
        self.sma_fast = sma_fast
        self.sma_medium = sma_medium
        self.sma_slow = sma_slow

        # Validate SMA periods
        if not (sma_fast < sma_medium < sma_slow):
            raise ValueError(
                "SMA periods must be in ascending order: fast < medium < slow"
            )

    def calculate_sma(self, data: pd.DataFrame, period: int) -> pd.Series:
        """
        Calculate Simple Moving Average for the given period.

        Args:
            data: DataFrame with OHLCV data
            period: Period for SMA calculation

        Returns:
            Series with SMA values

        Raises:
            ValueError: If data is invalid or period is non-positive
        """
        if data.empty:
            raise ValueError("Data cannot be empty")

        if period <= 0:
            raise ValueError("Period must be positive")

        if "close" not in data.columns:
            raise ValueError("Data must contain 'close' column")

        if len(data) < period:
            raise ValueError(f"Data length ({len(data)}) must be >= period ({period})")

        return data["close"].rolling(window=period, min_periods=period).mean()

    def calculate_multiple_smas(self, data: pd.DataFrame) -> Dict[str, pd.Series]:
        """
        Calculate all configured SMAs for the given data.

        Args:
            data: DataFrame with OHLCV data

        Returns:
            Dictionary with SMA series for each period
        """
        return {
            "sma_fast": self.calculate_sma(data, self.sma_fast),
            "sma_medium": self.calculate_sma(data, self.sma_medium),
            "sma_slow": self.calculate_sma(data, self.sma_slow),
        }

    def identify_trend_direction(
        self, sma_fast: float, sma_medium: float, sma_slow: float
    ) -> TrendDirection:
        """
        Identify trend direction using SMA divergence.

        Args:
            sma_fast: Fast SMA value
            sma_medium: Medium SMA value
            sma_slow: Slow SMA value

        Returns:
            TrendDirection enum value

        Raises:
            ValueError: If any SMA value is invalid
        """
        # Validate inputs
        if any(pd.isna([sma_fast, sma_medium, sma_slow])):
            raise ValueError("SMA values cannot be NaN")

        if any(val <= 0 for val in [sma_fast, sma_medium, sma_slow]):
            raise ValueError("SMA values must be positive")

        # Check for bullish divergence: SMA 30 > SMA 45 > SMA 60
        if sma_fast > sma_medium > sma_slow:
            return TrendDirection.BULLISH

        # Check for bearish divergence: SMA 30 < SMA 45 < SMA 60
        elif sma_fast < sma_medium < sma_slow:
            return TrendDirection.BEARISH

        # Otherwise, trend is neutral/sideways
        else:
            return TrendDirection.NEUTRAL

    def analyze_trend_from_data(self, data: pd.DataFrame) -> Dict[str, any]:
        """
        Analyze trend direction from market data.

        Args:
            data: DataFrame with OHLCV data

        Returns:
            Dictionary containing trend analysis results
        """
        # Calculate SMAs
        smas = self.calculate_multiple_smas(data)

        # Get the latest SMA values
        latest_sma_fast = smas["sma_fast"].iloc[-1]
        latest_sma_medium = smas["sma_medium"].iloc[-1]
        latest_sma_slow = smas["sma_slow"].iloc[-1]

        # Identify trend direction
        trend_direction = self.identify_trend_direction(
            latest_sma_fast, latest_sma_medium, latest_sma_slow
        )

        return {
            "trend_direction": trend_direction,
            "sma_fast": latest_sma_fast,
            "sma_medium": latest_sma_medium,
            "sma_slow": latest_sma_slow,
            "sma_values": smas,
            "analysis_timestamp": data.index[-1]
            if hasattr(data.index, "name")
            else None,
        }

    def detect_pullback(
        self,
        data: pd.DataFrame,
        trend: TrendDirection,
        pullback_threshold: float = 0.02,
        lookback_periods: int = 20,
        min_pullback_periods: int = 3,
        max_pullback_periods: int = 10,
    ) -> Dict[str, any]:
        """
        Detect pullback opportunities on smaller timeframes with enhanced logic.

        Args:
            data: DataFrame with OHLCV data
            trend: Current trend direction from larger timeframe
            pullback_threshold: Minimum pullback percentage (default: 2%)
            lookback_periods: Number of periods to look back for swing levels
            min_pullback_periods: Minimum periods for a valid pullback
            max_pullback_periods: Maximum periods for a valid pullback

        Returns:
            Dictionary containing pullback analysis results
        """
        if data.empty or len(data) < lookback_periods:
            return {
                "pullback_detected": False,
                "reason": "Insufficient data for pullback analysis",
                "pullback_strength": 0.0,
                "entry_quality": 0.0,
            }

        if trend == TrendDirection.NEUTRAL:
            return {
                "pullback_detected": False,
                "reason": "No clear trend direction for pullback analysis",
                "pullback_strength": 0.0,
                "entry_quality": 0.0,
            }

        # Get recent price data
        recent_data = data.tail(lookback_periods)
        current_price = recent_data["close"].iloc[-1]

        if trend == TrendDirection.BULLISH:
            return self._detect_bullish_pullback(
                recent_data,
                current_price,
                pullback_threshold,
                min_pullback_periods,
                max_pullback_periods,
            )
        else:  # BEARISH trend
            return self._detect_bearish_pullback(
                recent_data,
                current_price,
                pullback_threshold,
                min_pullback_periods,
                max_pullback_periods,
            )

    def _detect_bullish_pullback(
        self,
        data: pd.DataFrame,
        current_price: float,
        threshold: float,
        min_periods: int,
        max_periods: int,
    ) -> Dict[str, any]:
        """Detect pullback in bullish trend with enhanced criteria."""
        recent_high = data["high"].max()
        recent_high_idx = data["high"].idxmax()
        pullback_percentage = (recent_high - current_price) / recent_high

        # Check pullback duration
        periods_since_high = len(data) - data.index.get_loc(recent_high_idx) - 1

        # Enhanced recovery signs
        recovery_signs = self._is_showing_recovery_signs(data, "bullish")
        volume_confirmation = self._check_volume_confirmation(data, "bullish")

        # Calculate pullback strength (0-1 scale)
        pullback_strength = min(pullback_percentage / (threshold * 2), 1.0)

        # Calculate entry quality based on multiple factors
        entry_quality = self._calculate_entry_quality(
            data, "bullish", pullback_percentage, recovery_signs, volume_confirmation
        )

        # Enhanced pullback detection criteria
        pullback_detected = (
            pullback_percentage >= threshold
            and min_periods <= periods_since_high <= max_periods
            and recovery_signs
            and entry_quality > 0.5  # Minimum quality threshold
        )

        return {
            "pullback_detected": pullback_detected,
            "pullback_percentage": pullback_percentage,
            "pullback_strength": pullback_strength,
            "entry_quality": entry_quality,
            "recent_high": recent_high,
            "current_price": current_price,
            "periods_since_extreme": periods_since_high,
            "trend": "BULLISH",
            "recovery_signs": recovery_signs,
            "volume_confirmation": volume_confirmation,
            "support_level": self._find_support_resistance_level(data, "support"),
        }

    def _detect_bearish_pullback(
        self,
        data: pd.DataFrame,
        current_price: float,
        threshold: float,
        min_periods: int,
        max_periods: int,
    ) -> Dict[str, any]:
        """Detect pullback in bearish trend with enhanced criteria."""
        recent_low = data["low"].min()
        recent_low_idx = data["low"].idxmin()
        pullback_percentage = (current_price - recent_low) / recent_low

        # Check pullback duration
        periods_since_low = len(data) - data.index.get_loc(recent_low_idx) - 1

        # Enhanced recovery signs
        recovery_signs = self._is_showing_recovery_signs(data, "bearish")
        volume_confirmation = self._check_volume_confirmation(data, "bearish")

        # Calculate pullback strength (0-1 scale)
        pullback_strength = min(pullback_percentage / (threshold * 2), 1.0)

        # Calculate entry quality based on multiple factors
        entry_quality = self._calculate_entry_quality(
            data, "bearish", pullback_percentage, recovery_signs, volume_confirmation
        )

        # Enhanced pullback detection criteria
        pullback_detected = (
            pullback_percentage >= threshold
            and min_periods <= periods_since_low <= max_periods
            and recovery_signs
            and entry_quality > 0.5  # Minimum quality threshold
        )

        return {
            "pullback_detected": pullback_detected,
            "pullback_percentage": pullback_percentage,
            "pullback_strength": pullback_strength,
            "entry_quality": entry_quality,
            "recent_low": recent_low,
            "current_price": current_price,
            "periods_since_extreme": periods_since_low,
            "trend": "BEARISH",
            "recovery_signs": recovery_signs,
            "volume_confirmation": volume_confirmation,
            "resistance_level": self._find_support_resistance_level(data, "resistance"),
        }

    def _is_showing_recovery_signs(self, data: pd.DataFrame, direction: str) -> bool:
        """
        Check if price is showing signs of recovery/resumption of trend.

        Args:
            data: Recent price data
            direction: 'bullish' or 'bearish'

        Returns:
            Boolean indicating if recovery signs are present
        """
        if len(data) < 5:
            return False

        # Get recent price data for analysis
        recent_closes = data["close"].tail(5).values
        recent_highs = data["high"].tail(5).values
        recent_lows = data["low"].tail(5).values

        if direction == "bullish":
            # Enhanced bullish recovery signs
            # 1. Recent upward momentum
            upward_momentum = recent_closes[-1] > recent_closes[-2]

            # 2. Higher lows pattern
            recent_low = min(recent_lows[-3:])
            previous_low = min(recent_lows[-5:-2])
            higher_lows = recent_low >= previous_low

            # 3. Price above recent average
            recent_avg = sum(recent_closes[-3:]) / 3
            above_average = recent_closes[-1] > recent_avg

            return upward_momentum and (higher_lows or above_average)

        else:  # bearish
            # Enhanced bearish recovery signs
            # 1. Recent downward momentum
            downward_momentum = recent_closes[-1] < recent_closes[-2]

            # 2. Lower highs pattern
            recent_high = max(recent_highs[-3:])
            previous_high = max(recent_highs[-5:-2])
            lower_highs = recent_high <= previous_high

            # 3. Price below recent average
            recent_avg = sum(recent_closes[-3:]) / 3
            below_average = recent_closes[-1] < recent_avg

            return downward_momentum and (lower_highs or below_average)

    def _check_volume_confirmation(self, data: pd.DataFrame, direction: str) -> bool:
        """
        Check if volume confirms the price movement direction.

        Args:
            data: Recent price data with volume
            direction: 'bullish' or 'bearish'

        Returns:
            Boolean indicating if volume confirms the movement
        """
        if len(data) < 3 or "volume" not in data.columns:
            return True  # Default to True if no volume data

        recent_volumes = data["volume"].tail(3).values
        recent_closes = data["close"].tail(3).values

        # Calculate average volume
        avg_volume = sum(recent_volumes) / len(recent_volumes)
        latest_volume = recent_volumes[-1]

        if direction == "bullish":
            # For bullish recovery, we want higher volume on up moves
            price_up = recent_closes[-1] > recent_closes[-2]
            volume_above_avg = latest_volume > avg_volume * 1.1  # 10% above average
            return (
                not price_up or volume_above_avg
            )  # Either no up move or confirmed by volume

        else:  # bearish
            # For bearish recovery, we want higher volume on down moves
            price_down = recent_closes[-1] < recent_closes[-2]
            volume_above_avg = latest_volume > avg_volume * 1.1  # 10% above average
            return (
                not price_down or volume_above_avg
            )  # Either no down move or confirmed by volume

    def _calculate_entry_quality(
        self,
        data: pd.DataFrame,
        direction: str,
        pullback_pct: float,
        recovery_signs: bool,
        volume_confirmation: bool,
    ) -> float:
        """
        Calculate entry quality score (0-1) based on multiple factors.

        Args:
            data: Recent price data
            direction: 'bullish' or 'bearish'
            pullback_pct: Pullback percentage
            recovery_signs: Whether recovery signs are present
            volume_confirmation: Whether volume confirms the move

        Returns:
            Entry quality score between 0 and 1
        """
        quality_score = 0.0

        # Base score from pullback percentage (deeper pullbacks get higher scores)
        pullback_score = min(pullback_pct / 0.05, 1.0)  # Max score at 5% pullback
        quality_score += pullback_score * 0.3

        # Recovery signs score
        if recovery_signs:
            quality_score += 0.3

        # Volume confirmation score
        if volume_confirmation:
            quality_score += 0.2

        # Support/resistance proximity score
        if direction == "bullish":
            support_level = self._find_support_resistance_level(data, "support")
            if support_level:
                current_price = data["close"].iloc[-1]
                proximity = abs(current_price - support_level) / current_price
                proximity_score = max(
                    0, 1 - proximity * 20
                )  # Closer to support = higher score
                quality_score += proximity_score * 0.2
        else:
            resistance_level = self._find_support_resistance_level(data, "resistance")
            if resistance_level:
                current_price = data["close"].iloc[-1]
                proximity = abs(current_price - resistance_level) / current_price
                proximity_score = max(
                    0, 1 - proximity * 20
                )  # Closer to resistance = higher score
                quality_score += proximity_score * 0.2

        return min(quality_score, 1.0)

    def _find_support_resistance_level(
        self, data: pd.DataFrame, level_type: str
    ) -> float:
        """
        Find support or resistance level from recent price action.

        Args:
            data: Price data
            level_type: 'support' or 'resistance'

        Returns:
            Support or resistance level price
        """
        if len(data) < 10:
            return None

        if level_type == "support":
            # Find recent significant low
            lows = data["low"].tail(10)
            return lows.min()
        else:  # resistance
            # Find recent significant high
            highs = data["high"].tail(10)
            return highs.max()

    def calculate_atr(self, data: pd.DataFrame, period: int = 14) -> pd.Series:
        """
        Calculate Average True Range (ATR) for volatility measurement.

        Args:
            data: DataFrame with OHLCV data
            period: Period for ATR calculation (default: 14)

        Returns:
            Series with ATR values

        Raises:
            ValueError: If data is invalid or period is non-positive
        """
        if data.empty:
            raise ValueError("Data cannot be empty")

        if period <= 0:
            raise ValueError("Period must be positive")

        required_columns = ["high", "low", "close"]
        if not all(col in data.columns for col in required_columns):
            raise ValueError(f"Data must contain columns: {required_columns}")

        if len(data) < period + 1:  # Need one extra period for previous close
            raise ValueError(f"Data length must be >= period + 1 ({period + 1})")

        # Calculate True Range components
        data = data.copy()
        data["prev_close"] = data["close"].shift(1)

        # True Range is the maximum of:
        # 1. High - Low
        # 2. High - Previous Close (absolute)
        # 3. Low - Previous Close (absolute)
        data["tr1"] = data["high"] - data["low"]
        data["tr2"] = abs(data["high"] - data["prev_close"])
        data["tr3"] = abs(data["low"] - data["prev_close"])

        data["true_range"] = data[["tr1", "tr2", "tr3"]].max(axis=1)

        # Calculate ATR as simple moving average of True Range
        atr = data["true_range"].rolling(window=period, min_periods=period).mean()

        return atr

    def find_swing_levels(
        self,
        data: pd.DataFrame,
        lookback_periods: int = 20,
        min_swing_strength: int = 2,
    ) -> Dict[str, any]:
        """
        Find swing high and low levels for stop-loss placement with enhanced detection.

        Args:
            data: DataFrame with OHLCV data
            lookback_periods: Number of periods to look back for swing levels
            min_swing_strength: Minimum periods on each side for swing confirmation

        Returns:
            Dictionary containing swing levels information
        """
        if data.empty or len(data) < lookback_periods:
            return {
                "swing_high": None,
                "swing_low": None,
                "swing_high_index": None,
                "swing_low_index": None,
                "significant_levels": [],
                "reason": "Insufficient data for swing level analysis",
            }

        # Get recent data for analysis
        recent_data = data.tail(lookback_periods)

        # Find significant swing highs and lows
        swing_highs = self._find_swing_points(recent_data, "high", min_swing_strength)
        swing_lows = self._find_swing_points(recent_data, "low", min_swing_strength)

        # Get the most recent and significant levels
        primary_swing_high = (
            swing_highs[0] if swing_highs else recent_data["high"].max()
        )
        primary_swing_low = swing_lows[0] if swing_lows else recent_data["low"].min()

        # Find the index of primary swing levels
        swing_high_idx = recent_data["high"].idxmax()
        swing_low_idx = recent_data["low"].idxmin()

        # Calculate additional metrics
        current_price = recent_data["close"].iloc[-1]
        price_position = self._calculate_price_position(
            current_price, primary_swing_high, primary_swing_low
        )

        # Identify significant support and resistance levels
        significant_levels = self._identify_significant_levels(
            recent_data, swing_highs, swing_lows
        )

        return {
            "swing_high": primary_swing_high,
            "swing_low": primary_swing_low,
            "swing_high_index": swing_high_idx,
            "swing_low_index": swing_low_idx,
            "all_swing_highs": swing_highs,
            "all_swing_lows": swing_lows,
            "significant_levels": significant_levels,
            "price_position": price_position,
            "lookback_periods": lookback_periods,
            "current_price": current_price,
            "swing_range": primary_swing_high - primary_swing_low,
            "swing_range_percentage": (primary_swing_high - primary_swing_low)
            / primary_swing_low
            * 100,
        }

    def _find_swing_points(
        self, data: pd.DataFrame, price_type: str, min_strength: int
    ) -> list:
        """
        Find swing points (highs or lows) with minimum strength requirement.

        Args:
            data: Price data
            price_type: 'high' or 'low'
            min_strength: Minimum periods on each side for confirmation

        Returns:
            List of swing points sorted by significance
        """
        if len(data) < min_strength * 2 + 1:
            return []

        swing_points = []
        prices = data[price_type].values

        for i in range(min_strength, len(prices) - min_strength):
            is_swing = True
            current_price = prices[i]

            if price_type == "high":
                # Check if current point is higher than surrounding points
                for j in range(i - min_strength, i + min_strength + 1):
                    if j != i and prices[j] >= current_price:
                        is_swing = False
                        break
            else:  # low
                # Check if current point is lower than surrounding points
                for j in range(i - min_strength, i + min_strength + 1):
                    if j != i and prices[j] <= current_price:
                        is_swing = False
                        break

            if is_swing:
                swing_points.append({
                    "price": current_price,
                    "index": data.index[i],
                    "position": i,
                    "strength": self._calculate_swing_strength(prices, i, price_type),
                })

        # Sort by strength (most significant first)
        swing_points.sort(key=lambda x: x["strength"], reverse=True)
        return [point["price"] for point in swing_points]

    def _calculate_swing_strength(
        self, prices: list, index: int, price_type: str
    ) -> float:
        """Calculate the strength of a swing point based on price difference."""
        current_price = prices[index]

        # Calculate average distance to surrounding points
        distances = []
        for i in range(max(0, index - 5), min(len(prices), index + 6)):
            if i != index:
                distances.append(abs(current_price - prices[i]))

        return sum(distances) / len(distances) if distances else 0

    def _calculate_price_position(
        self, current_price: float, swing_high: float, swing_low: float
    ) -> float:
        """
        Calculate where current price sits within the swing range (0-1).

        Returns:
            0 = at swing low, 1 = at swing high, 0.5 = middle of range
        """
        if swing_high == swing_low:
            return 0.5
        return (current_price - swing_low) / (swing_high - swing_low)

    def _identify_significant_levels(
        self, data: pd.DataFrame, swing_highs: list, swing_lows: list
    ) -> list:
        """
        Identify significant support and resistance levels.

        Args:
            data: Price data
            swing_highs: List of swing high prices
            swing_lows: List of swing low prices

        Returns:
            List of significant price levels with their types
        """
        significant_levels = []
        current_price = data["close"].iloc[-1]

        # Add swing highs as resistance levels
        for high in swing_highs[:3]:  # Top 3 most significant
            if high > current_price:
                significant_levels.append({
                    "price": high,
                    "type": "resistance",
                    "distance_pct": (high - current_price) / current_price * 100,
                })

        # Add swing lows as support levels
        for low in swing_lows[:3]:  # Top 3 most significant
            if low < current_price:
                significant_levels.append({
                    "price": low,
                    "type": "support",
                    "distance_pct": (current_price - low) / current_price * 100,
                })

        # Sort by distance from current price
        significant_levels.sort(key=lambda x: abs(x["distance_pct"]))
        return significant_levels

    def analyze_multiple_timeframes(
        self, timeframe_data: Dict[str, pd.DataFrame]
    ) -> Dict[str, any]:
        """
        Analyze multiple timeframes for comprehensive trend analysis.

        Args:
            timeframe_data: Dictionary with timeframe as key and DataFrame as value

        Returns:
            Dictionary containing multi-timeframe analysis results
        """
        results = {}

        for timeframe, data in timeframe_data.items():
            try:
                # Perform trend analysis for each timeframe
                trend_analysis = self.analyze_trend_from_data(data)

                # Add ATR for volatility context
                atr = self.calculate_atr(data)
                latest_atr = atr.iloc[-1] if not atr.empty else None

                # Add swing levels
                swing_levels = self.find_swing_levels(data)

                results[timeframe] = {
                    "trend_analysis": trend_analysis,
                    "atr": latest_atr,
                    "swing_levels": swing_levels,
                    "data_points": len(data),
                }

            except Exception as e:
                results[timeframe] = {
                    "error": str(e),
                    "data_points": len(data) if data is not None else 0,
                }

        return results

    def get_trend_strength(
        self, sma_fast: float, sma_medium: float, sma_slow: float
    ) -> float:
        """
        Calculate trend strength based on SMA divergence.

        Args:
            sma_fast: Fast SMA value
            sma_medium: Medium SMA value
            sma_slow: Slow SMA value

        Returns:
            Trend strength as a float between 0 and 1
        """
        # Validate inputs
        if any(pd.isna([sma_fast, sma_medium, sma_slow])):
            return 0.0

        if any(val <= 0 for val in [sma_fast, sma_medium, sma_slow]):
            return 0.0

        # Calculate relative distances between SMAs
        fast_medium_diff = abs(sma_fast - sma_medium) / sma_medium
        medium_slow_diff = abs(sma_medium - sma_slow) / sma_slow

        # Average the differences and normalize
        avg_diff = (fast_medium_diff + medium_slow_diff) / 2

        # Cap at 1.0 and return as strength measure
        return min(avg_diff * 10, 1.0)  # Multiply by 10 to scale typical differences

    def prioritize_pullback_signals(self, signals: list) -> list:
        """
        Prioritize multiple pullback signals based on predefined criteria.

        Args:
            signals: List of pullback signal dictionaries

        Returns:
            List of signals sorted by priority (highest first)
        """
        if not signals:
            return []

        # Filter only detected pullbacks
        valid_signals = [s for s in signals if s.get("pullback_detected", False)]

        if not valid_signals:
            return []

        # Calculate priority score for each signal
        for signal in valid_signals:
            priority_score = self._calculate_signal_priority(signal)
            signal["priority_score"] = priority_score

        # Sort by priority score (highest first)
        valid_signals.sort(key=lambda x: x.get("priority_score", 0), reverse=True)

        return valid_signals

    def _calculate_signal_priority(self, signal: Dict[str, any]) -> float:
        """
        Calculate priority score for a pullback signal.

        Args:
            signal: Pullback signal dictionary

        Returns:
            Priority score (higher = better priority)
        """
        priority_score = 0.0

        # Entry quality weight (40%)
        entry_quality = signal.get("entry_quality", 0)
        priority_score += entry_quality * 0.4

        # Pullback strength weight (25%)
        pullback_strength = signal.get("pullback_strength", 0)
        priority_score += pullback_strength * 0.25

        # Recovery signs weight (20%)
        if signal.get("recovery_signs", False):
            priority_score += 0.2

        # Volume confirmation weight (15%)
        if signal.get("volume_confirmation", False):
            priority_score += 0.15

        # Bonus for optimal pullback percentage (3-5%)
        pullback_pct = signal.get("pullback_percentage", 0)
        if 0.03 <= pullback_pct <= 0.05:
            priority_score += 0.1

        # Penalty for excessive pullback (>8%)
        if pullback_pct > 0.08:
            priority_score -= 0.1

        return max(0, min(priority_score, 1.0))

    def analyze_pullback_with_timeframe_alignment(
        self,
        larger_tf_data: pd.DataFrame,
        smaller_tf_data: pd.DataFrame,
        pullback_threshold: float = 0.02,
    ) -> Dict[str, any]:
        """
        Analyze pullback with timeframe alignment for enhanced signal quality.

        Args:
            larger_tf_data: Data from larger timeframe (for trend)
            smaller_tf_data: Data from smaller timeframe (for entry)
            pullback_threshold: Minimum pullback percentage

        Returns:
            Dictionary containing comprehensive pullback analysis
        """
        # Analyze trend on larger timeframe
        larger_tf_analysis = self.analyze_trend_from_data(larger_tf_data)
        trend_direction = larger_tf_analysis["trend_direction"]

        if trend_direction == TrendDirection.NEUTRAL:
            return {
                "pullback_detected": False,
                "reason": "No clear trend on larger timeframe",
                "timeframe_alignment": False,
            }

        # Detect pullback on smaller timeframe
        pullback_analysis = self.detect_pullback(
            smaller_tf_data, trend_direction, pullback_threshold
        )

        # Check timeframe alignment
        smaller_tf_analysis = self.analyze_trend_from_data(smaller_tf_data)
        timeframe_alignment = self._check_timeframe_alignment(
            larger_tf_analysis, smaller_tf_analysis, trend_direction
        )

        # Combine results
        result = {
            **pullback_analysis,
            "larger_timeframe_trend": larger_tf_analysis,
            "smaller_timeframe_analysis": smaller_tf_analysis,
            "timeframe_alignment": timeframe_alignment,
            "alignment_strength": self._calculate_alignment_strength(
                larger_tf_analysis, smaller_tf_analysis
            ),
        }

        # Adjust entry quality based on timeframe alignment
        if timeframe_alignment and pullback_analysis.get("pullback_detected", False):
            original_quality = result.get("entry_quality", 0)
            result["entry_quality"] = min(original_quality * 1.2, 1.0)  # 20% bonus

        return result

    def _check_timeframe_alignment(
        self,
        larger_tf_analysis: Dict,
        smaller_tf_analysis: Dict,
        expected_trend: TrendDirection,
    ) -> bool:
        """
        Check if smaller timeframe aligns with larger timeframe trend.

        Args:
            larger_tf_analysis: Analysis from larger timeframe
            smaller_tf_analysis: Analysis from smaller timeframe
            expected_trend: Expected trend direction

        Returns:
            Boolean indicating if timeframes are aligned
        """
        larger_trend = larger_tf_analysis.get("trend_direction")
        smaller_trend = smaller_tf_analysis.get("trend_direction")

        # Perfect alignment: both timeframes show same trend
        if larger_trend == smaller_trend == expected_trend:
            return True

        # Acceptable alignment: larger timeframe shows trend, smaller is neutral
        if larger_trend == expected_trend and smaller_trend == TrendDirection.NEUTRAL:
            return True

        return False

    def _calculate_alignment_strength(
        self, larger_tf_analysis: Dict, smaller_tf_analysis: Dict
    ) -> float:
        """
        Calculate the strength of timeframe alignment.

        Args:
            larger_tf_analysis: Analysis from larger timeframe
            smaller_tf_analysis: Analysis from smaller timeframe

        Returns:
            Alignment strength score (0-1)
        """
        larger_trend = larger_tf_analysis.get("trend_direction")
        smaller_trend = smaller_tf_analysis.get("trend_direction")

        # Get trend strength from both timeframes
        larger_sma_fast = larger_tf_analysis.get("sma_fast", 0)
        larger_sma_medium = larger_tf_analysis.get("sma_medium", 0)
        larger_sma_slow = larger_tf_analysis.get("sma_slow", 0)

        smaller_sma_fast = smaller_tf_analysis.get("sma_fast", 0)
        smaller_sma_medium = smaller_tf_analysis.get("sma_medium", 0)
        smaller_sma_slow = smaller_tf_analysis.get("sma_slow", 0)

        larger_strength = self.get_trend_strength(
            larger_sma_fast, larger_sma_medium, larger_sma_slow
        )
        smaller_strength = self.get_trend_strength(
            smaller_sma_fast, smaller_sma_medium, smaller_sma_slow
        )

        # Calculate alignment score
        if larger_trend == smaller_trend:
            # Same trend direction - high alignment
            return (larger_strength + smaller_strength) / 2
        elif smaller_trend == TrendDirection.NEUTRAL:
            # Neutral smaller timeframe - moderate alignment
            return larger_strength * 0.7
        else:
            # Conflicting trends - low alignment
            return max(0, larger_strength - smaller_strength) * 0.3
