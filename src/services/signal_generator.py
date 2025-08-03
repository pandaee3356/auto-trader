"""
Signal Generation System for the SMA divergence trading system.

This module provides comprehensive signal generation capabilities including
multi-timeframe analysis, entry/exit signal generation, signal validation,
and prioritization mechanisms.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from ..models.data_models import Position, TradingSignal
from ..services.data_manager import DataManager
from ..services.technical_analysis import TechnicalAnalysisEngine, TrendDirection

logger = logging.getLogger(__name__)


class SignalGenerator:
    """
    Signal generator that combines trend and pullback analysis for multi-timeframe trading.

    This class provides methods for:
    - Multi-timeframe signal generation
    - Entry and exit signal generation
    - Signal strength validation and filtering
    - Signal prioritization when multiple opportunities exist
    """

    def __init__(
        self,
        data_manager: DataManager,
        technical_engine: TechnicalAnalysisEngine,
        trend_timeframe: str = "4h",
        entry_timeframe: str = "1h",
        min_signal_confidence: float = 0.6,
        max_signals_per_symbol: int = 1,
    ):
        """
        Initialize the signal generator.

        Args:
            data_manager: Data manager for fetching market data
            technical_engine: Technical analysis engine for calculations
            trend_timeframe: Timeframe for trend analysis (default: "4h")
            entry_timeframe: Timeframe for entry signal analysis (default: "1h")
            min_signal_confidence: Minimum confidence threshold for signals (default: 0.6)
            max_signals_per_symbol: Maximum signals per symbol (default: 1)
        """
        self.data_manager = data_manager
        self.technical_engine = technical_engine
        self.trend_timeframe = trend_timeframe
        self.entry_timeframe = entry_timeframe
        self.min_signal_confidence = min_signal_confidence
        self.max_signals_per_symbol = max_signals_per_symbol

        # Signal generation parameters
        self.pullback_threshold = 0.02  # 2% minimum pullback
        self.lookback_periods = 20
        self.min_pullback_periods = 3
        self.max_pullback_periods = 10

        logger.info(
            f"SignalGenerator initialized with trend_timeframe={trend_timeframe}, "
            f"entry_timeframe={entry_timeframe}, min_confidence={min_signal_confidence}"
        )

    async def generate_entry_signal(self, symbol: str) -> Optional[TradingSignal]:
        """
        Generate entry signal for a specific symbol using multi-timeframe analysis.

        Args:
            symbol: Trading symbol (e.g., 'BTCUSDT')

        Returns:
            TradingSignal if valid signal found, None otherwise

        Raises:
            ValueError: If symbol is invalid or data cannot be fetched
        """
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Symbol must be a non-empty string")

        try:
            # Fetch data for both timeframes
            trend_data = await self.data_manager.fetch_historical_data(
                symbol, self.trend_timeframe, limit=100
            )
            entry_data = await self.data_manager.fetch_historical_data(
                symbol, self.entry_timeframe, limit=100
            )

            if trend_data.empty or entry_data.empty:
                logger.warning(f"Insufficient data for {symbol}")
                return None

            # Perform multi-timeframe analysis
            analysis_result = self._analyze_multi_timeframe(
                symbol, trend_data, entry_data
            )

            if not analysis_result["signal_detected"]:
                return None

            # Generate the trading signal
            signal = self._create_trading_signal(symbol, analysis_result)

            # Validate signal strength
            if not self._validate_signal_strength(signal):
                logger.debug(f"Signal for {symbol} failed strength validation")
                return None

            logger.info(f"Generated entry signal for {symbol}: {signal.direction}")
            return signal

        except Exception as e:
            logger.error(f"Error generating entry signal for {symbol}: {e}")
            return None

    async def generate_exit_signal(self, position: Position) -> Optional[TradingSignal]:
        """
        Generate exit signal for an existing position.

        Args:
            position: Current position to evaluate for exit

        Returns:
            TradingSignal for exit if conditions met, None otherwise
        """
        if not isinstance(position, Position):
            raise ValueError("Position must be a Position instance")

        try:
            # Fetch current market data
            current_data = await self.data_manager.fetch_historical_data(
                position.symbol, self.entry_timeframe, limit=50
            )

            if current_data.empty:
                logger.warning(f"No data available for exit signal: {position.symbol}")
                return None

            current_price = current_data["close"].iloc[-1]

            # Check stop-loss conditions
            if self._check_stop_loss_hit(position, current_price):
                return self._create_exit_signal(
                    position, current_price, "stop_loss", "Stop loss triggered"
                )

            # Check take-profit conditions
            tp_result = self._check_take_profit_hit(position, current_price)
            if tp_result["hit"]:
                return self._create_exit_signal(
                    position,
                    tp_result["price"],
                    "take_profit",
                    f"Take profit {tp_result['level']} triggered",
                )

            # Check trend reversal conditions
            if self._check_trend_reversal(position, current_data):
                return self._create_exit_signal(
                    position, current_price, "trend_reversal", "Trend reversal detected"
                )

            # No exit conditions met
            return None

        except Exception as e:
            logger.error(f"Error generating exit signal for {position.symbol}: {e}")
            return None

    def validate_signal_strength(self, signal: TradingSignal) -> float:
        """
        Validate and calculate signal strength score.

        Args:
            signal: Trading signal to validate

        Returns:
            Signal strength score between 0 and 1
        """
        if not isinstance(signal, TradingSignal):
            return 0.0

        try:
            # Base confidence from signal
            strength_score = signal.confidence

            # Analyze timeframe alignment from signal metadata
            timeframe_analysis = signal.timeframe_analysis
            if timeframe_analysis:
                # Check trend alignment
                trend_alignment = timeframe_analysis.get("trend_alignment", 0.5)
                strength_score *= 0.7 + 0.3 * trend_alignment

                # Check pullback quality
                pullback_quality = timeframe_analysis.get("pullback_quality", 0.5)
                strength_score *= 0.8 + 0.2 * pullback_quality

                # Check volume confirmation
                volume_confirmation = timeframe_analysis.get(
                    "volume_confirmation", False
                )
                if volume_confirmation:
                    strength_score *= 1.1

            return min(strength_score, 1.0)

        except Exception as e:
            logger.error(f"Error validating signal strength: {e}")
            return 0.0

    def filter_signals(self, signals: List[TradingSignal]) -> List[TradingSignal]:
        """
        Filter signals based on quality and prioritization criteria.

        Args:
            signals: List of trading signals to filter

        Returns:
            Filtered and prioritized list of signals
        """
        if not signals:
            return []

        try:
            # Filter by minimum confidence
            filtered_signals = [
                signal
                for signal in signals
                if signal.confidence >= self.min_signal_confidence
            ]

            # Group by symbol and apply max signals per symbol limit
            symbol_signals = {}
            for signal in filtered_signals:
                if signal.symbol not in symbol_signals:
                    symbol_signals[signal.symbol] = []
                symbol_signals[signal.symbol].append(signal)

            # Select best signals per symbol
            final_signals = []
            for symbol, symbol_signal_list in symbol_signals.items():
                # Sort by confidence (highest first)
                symbol_signal_list.sort(key=lambda x: x.confidence, reverse=True)

                # Take up to max_signals_per_symbol
                selected = symbol_signal_list[: self.max_signals_per_symbol]
                final_signals.extend(selected)

            # Sort final signals by confidence
            final_signals.sort(key=lambda x: x.confidence, reverse=True)

            logger.info(
                f"Filtered {len(signals)} signals to {len(final_signals)} "
                f"high-quality signals"
            )
            return final_signals

        except Exception as e:
            logger.error(f"Error filtering signals: {e}")
            return []

    def prioritize_signals(self, signals: List[TradingSignal]) -> List[TradingSignal]:
        """
        Prioritize signals when multiple opportunities exist simultaneously.

        Args:
            signals: List of trading signals to prioritize

        Returns:
            List of signals sorted by priority (highest first)
        """
        if not signals:
            return []

        try:
            # Calculate priority score for each signal
            for signal in signals:
                priority_score = self._calculate_signal_priority(signal)
                # Store priority in timeframe_analysis for reference
                if (
                    not hasattr(signal, "timeframe_analysis")
                    or signal.timeframe_analysis is None
                ):
                    signal.timeframe_analysis = {}
                signal.timeframe_analysis["priority_score"] = priority_score

            # Sort by priority score (highest first)
            prioritized_signals = sorted(
                signals,
                key=lambda x: x.timeframe_analysis.get("priority_score", 0),
                reverse=True,
            )

            logger.info(f"Prioritized {len(signals)} signals")
            return prioritized_signals

        except Exception as e:
            logger.error(f"Error prioritizing signals: {e}")
            return signals  # Return original list if error occurs

    def _analyze_multi_timeframe(
        self, symbol: str, trend_data: pd.DataFrame, entry_data: pd.DataFrame
    ) -> Dict:
        """Analyze multiple timeframes for signal generation."""
        try:
            # Analyze trend on larger timeframe
            trend_analysis = self.technical_engine.analyze_trend_from_data(trend_data)
            trend_direction = trend_analysis["trend_direction"]

            # Skip if no clear trend
            if trend_direction == TrendDirection.NEUTRAL:
                return {
                    "signal_detected": False,
                    "reason": "No clear trend direction",
                    "trend_direction": trend_direction,
                }

            # Analyze pullback on smaller timeframe
            pullback_analysis = self.technical_engine.detect_pullback(
                entry_data,
                trend_direction,
                self.pullback_threshold,
                self.lookback_periods,
                self.min_pullback_periods,
                self.max_pullback_periods,
            )

            # Check if pullback signal is detected
            if not pullback_analysis["pullback_detected"]:
                return {
                    "signal_detected": False,
                    "reason": "No valid pullback detected",
                    "trend_direction": trend_direction,
                    "pullback_analysis": pullback_analysis,
                }

            # Calculate additional metrics
            current_price = entry_data["close"].iloc[-1]
            atr = self.technical_engine.calculate_atr(entry_data)
            latest_atr = atr.iloc[-1] if not atr.empty else None

            swing_levels = self.technical_engine.find_swing_levels(entry_data)

            # Calculate signal confidence
            confidence = self._calculate_signal_confidence(
                trend_analysis, pullback_analysis, swing_levels
            )

            return {
                "signal_detected": True,
                "trend_direction": trend_direction,
                "trend_analysis": trend_analysis,
                "pullback_analysis": pullback_analysis,
                "current_price": current_price,
                "atr": latest_atr,
                "swing_levels": swing_levels,
                "confidence": confidence,
                "symbol": symbol,
                "timestamp": datetime.now(),
            }

        except Exception as e:
            logger.error(f"Error in multi-timeframe analysis for {symbol}: {e}")
            return {
                "signal_detected": False,
                "reason": f"Analysis error: {str(e)}",
            }

    def _create_trading_signal(self, symbol: str, analysis: Dict) -> TradingSignal:
        """Create a TradingSignal from analysis results."""
        trend_direction = analysis["trend_direction"]
        current_price = analysis["current_price"]
        atr = analysis["atr"]
        swing_levels = analysis["swing_levels"]
        pullback_analysis = analysis["pullback_analysis"]

        # Determine signal direction
        direction = "BUY" if trend_direction == TrendDirection.BULLISH else "SELL"

        # Calculate stop loss using ATR and swing levels
        stop_loss = self._calculate_stop_loss(
            current_price, direction, atr, swing_levels
        )

        # Calculate take profit levels
        take_profit_levels = self._calculate_take_profit_levels(
            current_price, stop_loss, direction
        )

        # Calculate position size (placeholder - will be handled by risk manager)
        position_size = 1.0  # Will be calculated by risk manager

        # Create reason string
        reason = self._create_signal_reason(trend_direction, pullback_analysis)

        # Create timeframe analysis metadata
        timeframe_analysis = {
            "trend_timeframe": self.trend_timeframe,
            "entry_timeframe": self.entry_timeframe,
            "trend_direction": trend_direction.value,
            "pullback_strength": pullback_analysis.get("pullback_strength", 0),
            "entry_quality": pullback_analysis.get("entry_quality", 0),
            "volume_confirmation": pullback_analysis.get("volume_confirmation", False),
            "atr": atr,
            "swing_high": swing_levels.get("swing_high"),
            "swing_low": swing_levels.get("swing_low"),
        }

        return TradingSignal(
            symbol=symbol,
            direction=direction,
            entry_price=current_price,
            stop_loss=stop_loss,
            take_profit=take_profit_levels,
            position_size=position_size,
            confidence=analysis["confidence"],
            timestamp=analysis["timestamp"],
            reason=reason,
            timeframe_analysis=timeframe_analysis,
        )

    def _calculate_signal_confidence(
        self, trend_analysis: Dict, pullback_analysis: Dict, swing_levels: Dict
    ) -> float:
        """Calculate overall signal confidence score."""
        confidence = 0.0

        # Base confidence from trend strength
        sma_fast = trend_analysis["sma_fast"]
        sma_medium = trend_analysis["sma_medium"]
        sma_slow = trend_analysis["sma_slow"]

        trend_strength = self.technical_engine.get_trend_strength(
            sma_fast, sma_medium, sma_slow
        )
        confidence += trend_strength * 0.3

        # Pullback quality contribution
        entry_quality = pullback_analysis.get("entry_quality", 0)
        confidence += entry_quality * 0.4

        # Volume confirmation bonus
        if pullback_analysis.get("volume_confirmation", False):
            confidence += 0.15

        # Recovery signs bonus
        if pullback_analysis.get("recovery_signs", False):
            confidence += 0.15

        return min(confidence, 1.0)

    def _calculate_stop_loss(
        self, entry_price: float, direction: str, atr: float, swing_levels: Dict
    ) -> float:
        """Calculate stop loss level using ATR and swing levels."""
        if direction == "BUY":
            # For buy signals, stop loss below entry
            atr_stop = entry_price - (atr * 2.0) if atr else entry_price * 0.98
            swing_stop = swing_levels.get("swing_low", entry_price * 0.98)
            return min(atr_stop, swing_stop)
        else:
            # For sell signals, stop loss above entry
            atr_stop = entry_price + (atr * 2.0) if atr else entry_price * 1.02
            swing_stop = swing_levels.get("swing_high", entry_price * 1.02)
            return max(atr_stop, swing_stop)

    def _calculate_take_profit_levels(
        self, entry_price: float, stop_loss: float, direction: str
    ) -> List[float]:
        """Calculate take profit levels based on risk-reward ratios."""
        risk_distance = abs(entry_price - stop_loss)
        risk_reward_ratios = [2.0, 3.0]  # Default ratios

        take_profits = []
        for ratio in risk_reward_ratios:
            if direction == "BUY":
                tp = entry_price + (risk_distance * ratio)
            else:
                tp = entry_price - (risk_distance * ratio)
            take_profits.append(tp)

        return take_profits

    def _create_signal_reason(
        self, trend_direction: TrendDirection, pullback_analysis: Dict
    ) -> str:
        """Create human-readable reason for the signal."""
        trend_str = trend_direction.value.lower()
        pullback_strength = pullback_analysis.get("pullback_strength", 0)
        entry_quality = pullback_analysis.get("entry_quality", 0)

        return (
            f"{trend_str.capitalize()} trend with {pullback_strength:.1%} pullback, "
            f"entry quality: {entry_quality:.1%}"
        )

    def _validate_signal_strength(self, signal: TradingSignal) -> bool:
        """Validate if signal meets minimum strength requirements."""
        return signal.confidence >= self.min_signal_confidence

    def _calculate_signal_priority(self, signal: TradingSignal) -> float:
        """Calculate priority score for signal ranking."""
        priority_score = 0.0

        # Base score from confidence (40%)
        priority_score += signal.confidence * 0.4

        # Timeframe analysis contribution (60%)
        if signal.timeframe_analysis:
            # Entry quality (25%)
            entry_quality = signal.timeframe_analysis.get("entry_quality", 0)
            priority_score += entry_quality * 0.25

            # Pullback strength (20%)
            pullback_strength = signal.timeframe_analysis.get("pullback_strength", 0)
            priority_score += pullback_strength * 0.2

            # Volume confirmation (15%)
            if signal.timeframe_analysis.get("volume_confirmation", False):
                priority_score += 0.15

        return min(priority_score, 1.0)

    def _check_stop_loss_hit(self, position: Position, current_price: float) -> bool:
        """Check if stop loss has been hit."""
        if position.direction == "BUY":
            return current_price <= position.stop_loss
        else:
            return current_price >= position.stop_loss

    def _check_take_profit_hit(self, position: Position, current_price: float) -> Dict:
        """Check if any take profit level has been hit."""
        for i, tp_level in enumerate(position.take_profit):
            if position.direction == "BUY":
                if current_price >= tp_level:
                    return {"hit": True, "level": i + 1, "price": tp_level}
            else:
                if current_price <= tp_level:
                    return {"hit": True, "level": i + 1, "price": tp_level}

        return {"hit": False, "level": None, "price": None}

    def _check_trend_reversal(
        self, position: Position, current_data: pd.DataFrame
    ) -> bool:
        """Check if trend has reversed against the position."""
        try:
            # Analyze current trend
            trend_analysis = self.technical_engine.analyze_trend_from_data(current_data)
            current_trend = trend_analysis["trend_direction"]

            # Check for trend reversal
            if position.direction == "BUY" and current_trend == TrendDirection.BEARISH:
                return True
            elif (
                position.direction == "SELL" and current_trend == TrendDirection.BULLISH
            ):
                return True

            return False

        except Exception as e:
            logger.error(f"Error checking trend reversal: {e}")
            return False

    def _create_exit_signal(
        self, position: Position, exit_price: float, exit_type: str, reason: str
    ) -> TradingSignal:
        """Create exit signal from position."""
        # Exit signal has opposite direction
        exit_direction = "SELL" if position.direction == "BUY" else "BUY"

        # For exit signals, we use a dummy stop loss that passes validation
        # The actual exit logic is handled elsewhere
        dummy_stop_loss = (
            exit_price * 0.99 if exit_direction == "BUY" else exit_price * 1.01
        )

        return TradingSignal(
            symbol=position.symbol,
            direction=exit_direction,
            entry_price=exit_price,
            stop_loss=dummy_stop_loss,  # Dummy stop loss for validation
            take_profit=[exit_price * 1.01]
            if exit_direction == "BUY"
            else [exit_price * 0.99],  # Dummy take profit
            position_size=position.position_size,
            confidence=1.0,  # Exit signals have full confidence
            timestamp=datetime.now(),
            reason=reason,
            timeframe_analysis={
                "exit_type": exit_type,
                "original_entry_price": position.entry_price,
                "original_direction": position.direction,
            },
        )
