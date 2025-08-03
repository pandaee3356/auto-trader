"""
Risk Management System for the SMA divergence trading system.

This module provides comprehensive risk management including position sizing,
stop-loss calculation, take-profit levels, and drawdown monitoring.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from ..config import TradingConfig
from ..models.data_models import TradingSignal

logger = logging.getLogger(__name__)


class RiskManager:
    """
    Comprehensive risk management system for trading operations.

    This class provides:
    - Position sizing based on account balance and risk percentage
    - Stop-loss calculation using ATR and swing levels
    - Take-profit level calculation with configurable risk-reward ratios
    - Daily loss limit monitoring and enforcement
    - Maximum drawdown tracking and position size reduction
    - Circuit breaker functionality to halt trading during adverse conditions
    """

    def __init__(self, config: TradingConfig):
        """
        Initialize the risk manager.

        Args:
            config: Trading configuration containing risk parameters
        """
        self.config = config
        self.daily_pnl = 0.0
        self.peak_balance = 0.0
        self.current_balance = 0.0
        self.daily_trades = 0
        self.last_reset_date = datetime.now().date()
        self.circuit_breaker_active = False
        self.position_size_reduction_factor = 1.0

        # Risk tracking
        self.daily_losses = []
        self.consecutive_losses = 0
        self.max_consecutive_losses = 5  # Circuit breaker threshold

    def calculate_position_size(
        self,
        account_balance: float,
        risk_percentage: Optional[float] = None,
        stop_distance: float = 0.0,
        entry_price: float = 0.0,
    ) -> float:
        """
        Calculate position size based on account balance and risk parameters.

        Args:
            account_balance: Current account balance in USDT
            risk_percentage: Risk percentage per trade (uses config default if None)
            stop_distance: Distance to stop-loss in price units
            entry_price: Entry price for the trade

        Returns:
            Position size in base currency units

        Raises:
            ValueError: If parameters are invalid
        """
        if account_balance <= 0:
            raise ValueError("Account balance must be positive")

        if entry_price <= 0:
            raise ValueError("Entry price must be positive")

        if stop_distance <= 0:
            raise ValueError("Stop distance must be positive")

        # Use configured risk percentage if not provided
        risk_pct = risk_percentage or self.config.risk_per_trade

        if not 0 < risk_pct <= 1:
            raise ValueError("Risk percentage must be between 0 and 1")

        # Update current balance for drawdown tracking
        self.current_balance = account_balance
        if account_balance > self.peak_balance:
            self.peak_balance = account_balance

        # Check if circuit breaker is active
        if self.circuit_breaker_active:
            logger.warning("Circuit breaker active - position size set to 0")
            return 0.0

        # Calculate base position size
        risk_amount = account_balance * risk_pct

        # Calculate position size based on stop distance
        # Position size = Risk amount / Stop distance
        base_position_size = risk_amount / stop_distance

        # Apply position size reduction factor if drawdown is significant
        adjusted_position_size = (
            base_position_size * self.position_size_reduction_factor
        )

        # Ensure minimum position size requirements
        min_position_value = 10.0  # Minimum $10 position
        min_position_size = min_position_value / entry_price

        # For very small balances, respect the risk percentage rather than enforcing minimum
        if (
            adjusted_position_size < min_position_size
            and base_position_size >= min_position_size
        ):
            logger.warning(
                f"Calculated position size ({adjusted_position_size:.6f}) below minimum "
                f"({min_position_size:.6f}). Using minimum size."
            )
            adjusted_position_size = min_position_size

        logger.info(
            f"Position size calculated: {adjusted_position_size:.6f} "
            f"(Risk: {risk_pct:.2%}, Balance: ${account_balance:.2f}, "
            f"Stop distance: {stop_distance:.6f})"
        )

        return adjusted_position_size

    def set_stop_loss(
        self,
        entry_price: float,
        direction: str,
        atr_value: float,
        swing_levels: Optional[Dict] = None,
        atr_multiplier: Optional[float] = None,
    ) -> float:
        """
        Calculate stop-loss level using ATR and swing levels.

        Args:
            entry_price: Entry price for the trade
            direction: Trade direction ('BUY' or 'SELL')
            atr_value: Current ATR value for volatility measurement
            swing_levels: Dictionary containing swing high/low levels
            atr_multiplier: ATR multiplier (uses config default if None)

        Returns:
            Stop-loss price level

        Raises:
            ValueError: If parameters are invalid
        """
        if entry_price <= 0:
            raise ValueError("Entry price must be positive")

        if direction not in ["BUY", "SELL"]:
            raise ValueError("Direction must be 'BUY' or 'SELL'")

        if atr_value <= 0:
            raise ValueError("ATR value must be positive")

        # Use configured ATR multiplier if not provided
        multiplier = atr_multiplier or self.config.atr_multiplier

        if multiplier <= 0:
            raise ValueError("ATR multiplier must be positive")

        # Calculate ATR-based stop loss
        atr_stop_distance = atr_value * multiplier

        if direction == "BUY":
            atr_stop_loss = entry_price - atr_stop_distance

            # Consider swing low if available
            if swing_levels and swing_levels.get("swing_low"):
                swing_stop_loss = (
                    swing_levels["swing_low"] * 0.995
                )  # 0.5% buffer below swing low
                # Use the higher of ATR stop or swing stop for BUY orders
                stop_loss = max(atr_stop_loss, swing_stop_loss)
            else:
                stop_loss = atr_stop_loss

        else:  # SELL
            atr_stop_loss = entry_price + atr_stop_distance

            # Consider swing high if available
            if swing_levels and swing_levels.get("swing_high"):
                swing_stop_loss = (
                    swing_levels["swing_high"] * 1.005
                )  # 0.5% buffer above swing high
                # Use the lower of ATR stop or swing stop for SELL orders
                stop_loss = min(atr_stop_loss, swing_stop_loss)
            else:
                stop_loss = atr_stop_loss

        # Ensure stop loss is reasonable (not too close or too far)
        max_stop_distance = entry_price * 0.05  # Maximum 5% stop loss
        min_stop_distance = entry_price * 0.005  # Minimum 0.5% stop loss

        if direction == "BUY":
            if entry_price - stop_loss > max_stop_distance:
                stop_loss = entry_price - max_stop_distance
                logger.warning(
                    f"Stop loss adjusted to maximum distance: {stop_loss:.6f}"
                )
            elif entry_price - stop_loss < min_stop_distance:
                stop_loss = entry_price - min_stop_distance
                logger.warning(
                    f"Stop loss adjusted to minimum distance: {stop_loss:.6f}"
                )
        else:  # SELL
            if stop_loss - entry_price > max_stop_distance:
                stop_loss = entry_price + max_stop_distance
                logger.warning(
                    f"Stop loss adjusted to maximum distance: {stop_loss:.6f}"
                )
            elif stop_loss - entry_price < min_stop_distance:
                stop_loss = entry_price + min_stop_distance
                logger.warning(
                    f"Stop loss adjusted to minimum distance: {stop_loss:.6f}"
                )

        logger.info(
            f"Stop loss calculated: {stop_loss:.6f} "
            f"(Entry: {entry_price:.6f}, Direction: {direction}, "
            f"ATR: {atr_value:.6f}, Multiplier: {multiplier})"
        )

        return stop_loss

    def set_take_profit(
        self,
        entry_price: float,
        stop_loss: float,
        direction: str,
        risk_reward_ratios: Optional[List[float]] = None,
    ) -> List[float]:
        """
        Calculate take-profit levels with configurable risk-reward ratios.

        Args:
            entry_price: Entry price for the trade
            stop_loss: Stop-loss price level
            direction: Trade direction ('BUY' or 'SELL')
            risk_reward_ratios: List of risk-reward ratios (uses config default if None)

        Returns:
            List of take-profit price levels

        Raises:
            ValueError: If parameters are invalid
        """
        if entry_price <= 0:
            raise ValueError("Entry price must be positive")

        if stop_loss <= 0:
            raise ValueError("Stop loss must be positive")

        if direction not in ["BUY", "SELL"]:
            raise ValueError("Direction must be 'BUY' or 'SELL'")

        # Use configured risk-reward ratios if not provided
        ratios = risk_reward_ratios or self.config.risk_reward_ratios

        if not ratios or not all(ratio > 0 for ratio in ratios):
            raise ValueError("Risk-reward ratios must be positive")

        # Validate stop loss position relative to entry price
        if direction == "BUY" and stop_loss >= entry_price:
            raise ValueError("For BUY orders, stop loss must be below entry price")
        elif direction == "SELL" and stop_loss <= entry_price:
            raise ValueError("For SELL orders, stop loss must be above entry price")

        # Calculate risk distance
        risk_distance = abs(entry_price - stop_loss)

        take_profit_levels = []

        for ratio in ratios:
            if direction == "BUY":
                tp_level = entry_price + (risk_distance * ratio)
            else:  # SELL
                tp_level = entry_price - (risk_distance * ratio)

            # Ensure take-profit level is positive
            if tp_level > 0:
                take_profit_levels.append(tp_level)
            else:
                logger.warning(
                    f"Take-profit level {tp_level:.6f} is invalid for ratio {ratio}"
                )

        if not take_profit_levels:
            raise ValueError("No valid take-profit levels could be calculated")

        logger.info(
            f"Take-profit levels calculated: {[f'{tp:.6f}' for tp in take_profit_levels]} "
            f"(Entry: {entry_price:.6f}, Stop: {stop_loss:.6f}, Direction: {direction})"
        )

        return take_profit_levels

    def check_daily_limits(
        self, potential_loss: float = 0.0, account_balance: Optional[float] = None
    ) -> bool:
        """
        Check if daily loss limits would be exceeded.

        Args:
            potential_loss: Potential loss from a new trade
            account_balance: Current account balance (uses stored balance if None)

        Returns:
            True if trade is allowed, False if daily limits would be exceeded
        """
        # Reset daily tracking if new day
        current_date = datetime.now().date()
        if current_date != self.last_reset_date:
            self._reset_daily_tracking()

        # Use provided balance or stored balance
        balance = account_balance or self.current_balance

        # If no balance is available, cannot check limits
        if balance <= 0:
            logger.warning("No account balance available for daily limit check")
            return True  # Allow trade if we can't check limits

        # Calculate potential daily P&L
        potential_daily_pnl = self.daily_pnl - abs(potential_loss)

        # Check against daily loss limit
        max_daily_loss_amount = balance * self.config.max_daily_loss

        if abs(potential_daily_pnl) > max_daily_loss_amount:
            logger.warning(
                f"Daily loss limit would be exceeded. "
                f"Current daily P&L: ${self.daily_pnl:.2f}, "
                f"Potential loss: ${potential_loss:.2f}, "
                f"Limit: ${max_daily_loss_amount:.2f}"
            )
            return False

        return True

    def monitor_drawdown(self, current_balance: float) -> Dict[str, any]:
        """
        Monitor account drawdown and adjust position sizing if necessary.

        Args:
            current_balance: Current account balance

        Returns:
            Dictionary containing drawdown information and actions taken
        """
        if current_balance <= 0:
            raise ValueError("Current balance must be positive")

        self.current_balance = current_balance

        # Update peak balance
        if current_balance > self.peak_balance:
            self.peak_balance = current_balance

        # Calculate current drawdown
        if self.peak_balance > 0:
            current_drawdown = (self.peak_balance - current_balance) / self.peak_balance
        else:
            current_drawdown = 0.0

        # Determine actions based on drawdown level
        actions_taken = []

        # Moderate drawdown (50% of max allowed)
        moderate_threshold = self.config.max_drawdown * 0.5
        if current_drawdown >= moderate_threshold:
            # Reduce position sizes by 50%
            self.position_size_reduction_factor = 0.5
            actions_taken.append("Position size reduced to 50%")

        # High drawdown (75% of max allowed)
        high_threshold = self.config.max_drawdown * 0.75
        if current_drawdown >= high_threshold:
            # Further reduce position sizes to 25%
            self.position_size_reduction_factor = 0.25
            actions_taken.append("Position size reduced to 25%")

        # Maximum drawdown exceeded
        if current_drawdown >= self.config.max_drawdown:
            # Activate circuit breaker
            self.circuit_breaker_active = True
            self.position_size_reduction_factor = 0.0
            actions_taken.append("Circuit breaker activated - trading halted")

        # Recovery detection
        recovery_threshold = self.config.max_drawdown * 0.3
        if (
            current_drawdown < recovery_threshold
            and self.position_size_reduction_factor < 1.0
        ):
            # Gradually restore position sizing
            self.position_size_reduction_factor = min(
                1.0, self.position_size_reduction_factor + 0.25
            )
            actions_taken.append(
                f"Position size restored to {self.position_size_reduction_factor * 100:.0f}%"
            )

        # Deactivate circuit breaker if drawdown is manageable
        if current_drawdown < recovery_threshold and self.circuit_breaker_active:
            self.circuit_breaker_active = False
            actions_taken.append("Circuit breaker deactivated")

        result = {
            "current_drawdown": current_drawdown,
            "max_drawdown_limit": self.config.max_drawdown,
            "peak_balance": self.peak_balance,
            "current_balance": current_balance,
            "position_size_factor": self.position_size_reduction_factor,
            "circuit_breaker_active": self.circuit_breaker_active,
            "actions_taken": actions_taken,
        }

        if actions_taken:
            logger.warning(
                f"Drawdown monitoring actions: {', '.join(actions_taken)}. "
                f"Current drawdown: {current_drawdown:.2%}"
            )

        return result

    def update_daily_pnl(self, trade_pnl: float) -> None:
        """
        Update daily P&L tracking.

        Args:
            trade_pnl: P&L from completed trade
        """
        # Reset daily tracking if new day
        current_date = datetime.now().date()
        if current_date != self.last_reset_date:
            self._reset_daily_tracking()

        self.daily_pnl += trade_pnl
        self.daily_trades += 1

        # Track consecutive losses for circuit breaker
        if trade_pnl < 0:
            self.consecutive_losses += 1
            self.daily_losses.append(trade_pnl)
        else:
            self.consecutive_losses = 0

        # Check for circuit breaker activation due to consecutive losses
        if self.consecutive_losses >= self.max_consecutive_losses:
            self.circuit_breaker_active = True
            logger.warning(
                f"Circuit breaker activated due to {self.consecutive_losses} consecutive losses"
            )

        logger.info(
            f"Daily P&L updated: ${self.daily_pnl:.2f} "
            f"(Trade P&L: ${trade_pnl:.2f}, Daily trades: {self.daily_trades})"
        )

    def _reset_daily_tracking(self) -> None:
        """Reset daily tracking variables for a new day."""
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.daily_losses = []
        self.consecutive_losses = 0
        self.last_reset_date = datetime.now().date()

        # Reset circuit breaker if it was activated due to daily limits
        if self.circuit_breaker_active and self.current_balance > 0:
            current_drawdown = (
                self.peak_balance - self.current_balance
            ) / self.peak_balance
            if current_drawdown < self.config.max_drawdown:
                self.circuit_breaker_active = False
                logger.info("Circuit breaker reset for new trading day")

    def get_risk_metrics(self) -> Dict[str, any]:
        """
        Get current risk metrics and status.

        Returns:
            Dictionary containing current risk metrics
        """
        current_date = datetime.now().date()
        if current_date != self.last_reset_date:
            self._reset_daily_tracking()

        current_drawdown = 0.0
        if self.peak_balance > 0:
            current_drawdown = (
                self.peak_balance - self.current_balance
            ) / self.peak_balance

        return {
            "daily_pnl": self.daily_pnl,
            "daily_trades": self.daily_trades,
            "consecutive_losses": self.consecutive_losses,
            "current_drawdown": current_drawdown,
            "max_drawdown_limit": self.config.max_drawdown,
            "position_size_factor": self.position_size_reduction_factor,
            "circuit_breaker_active": self.circuit_breaker_active,
            "peak_balance": self.peak_balance,
            "current_balance": self.current_balance,
            "risk_per_trade": self.config.risk_per_trade,
            "max_daily_loss": self.config.max_daily_loss,
            "atr_multiplier": self.config.atr_multiplier,
            "risk_reward_ratios": self.config.risk_reward_ratios,
        }

    def validate_trade_signal(
        self, signal: TradingSignal, account_balance: float
    ) -> Dict[str, any]:
        """
        Validate a trading signal against current risk parameters.

        Args:
            signal: Trading signal to validate
            account_balance: Current account balance

        Returns:
            Dictionary containing validation results
        """
        validation_result = {
            "valid": True,
            "reasons": [],
            "warnings": [],
            "adjusted_position_size": signal.position_size,
        }

        # Check circuit breaker
        if self.circuit_breaker_active:
            validation_result["valid"] = False
            validation_result["reasons"].append("Circuit breaker is active")

        # Check daily limits
        potential_loss = signal.position_size * abs(
            signal.entry_price - signal.stop_loss
        )
        if not self.check_daily_limits(potential_loss, account_balance):
            validation_result["valid"] = False
            validation_result["reasons"].append("Daily loss limit would be exceeded")

        # Validate position size
        stop_distance = abs(signal.entry_price - signal.stop_loss)
        recommended_size = self.calculate_position_size(
            account_balance, None, stop_distance, signal.entry_price
        )

        if signal.position_size > recommended_size * 1.1:  # 10% tolerance
            validation_result["warnings"].append(
                f"Position size ({signal.position_size:.6f}) exceeds recommended size ({recommended_size:.6f})"
            )
            validation_result["adjusted_position_size"] = recommended_size

        # Validate risk-reward ratio
        for tp in signal.take_profit:
            if signal.direction == "BUY":
                risk = signal.entry_price - signal.stop_loss
                reward = tp - signal.entry_price
            else:
                risk = signal.stop_loss - signal.entry_price
                reward = signal.entry_price - tp

            if reward <= 0 or risk <= 0:
                validation_result["valid"] = False
                validation_result["reasons"].append("Invalid risk-reward calculation")
                break

            rr_ratio = reward / risk
            if rr_ratio < 1.0:  # Minimum 1:1 risk-reward
                validation_result["warnings"].append(
                    f"Risk-reward ratio ({rr_ratio:.2f}) is below recommended minimum (1.0)"
                )

        return validation_result
