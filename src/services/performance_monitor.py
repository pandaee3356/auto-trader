"""
Performance monitoring and metrics calculation for the SMA divergence trading system.

This module provides comprehensive performance tracking including win rate, profit factor,
Sharpe ratio, drawdown monitoring, and running statistics for daily, weekly, and monthly periods.
"""

import logging
from collections import deque
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import numpy as np

from ..models.data_models import CompletedTrade, PerformanceMetrics

logger = logging.getLogger(__name__)


class PerformanceMonitor:
    """
    Monitors and calculates performance metrics for the trading system.

    Tracks running statistics for daily, weekly, and monthly performance,
    calculates key metrics like win rate, profit factor, and Sharpe ratio,
    and monitors maximum drawdown.
    """

    def __init__(self, risk_free_rate: float = 0.02):
        """
        Initialize the performance monitor.

        Args:
            risk_free_rate: Annual risk-free rate for Sharpe ratio calculation (default 2%)
        """
        self.risk_free_rate = risk_free_rate
        self.trades: List[CompletedTrade] = []
        self.daily_returns: Dict[str, float] = {}  # date -> daily return
        self.running_balance = 10000.0  # Starting balance in USDT
        self.peak_balance = self.running_balance
        self.current_drawdown = 0.0
        self.max_drawdown = 0.0

        # Running statistics storage
        self.daily_stats: Dict[str, Dict] = {}
        self.weekly_stats: Dict[str, Dict] = {}
        self.monthly_stats: Dict[str, Dict] = {}

        # Performance tracking windows
        self.daily_pnl_window = deque(maxlen=30)  # Last 30 days
        self.trade_window = deque(maxlen=100)  # Last 100 trades

        logger.info(
            "Performance monitor initialized with risk-free rate: %.2f%%",
            risk_free_rate * 100,
        )

    def add_trade(self, trade: CompletedTrade) -> None:
        """
        Add a completed trade to the performance tracking.

        Args:
            trade: The completed trade to add
        """
        try:
            self.trades.append(trade)
            self.trade_window.append(trade)

            # Update running balance
            self.running_balance += trade.pnl_usdt

            # Update peak balance and drawdown
            if self.running_balance > self.peak_balance:
                self.peak_balance = self.running_balance
                self.current_drawdown = 0.0
            else:
                self.current_drawdown = (
                    self.peak_balance - self.running_balance
                ) / self.peak_balance
                self.max_drawdown = max(self.max_drawdown, self.current_drawdown)

            # Update daily returns
            trade_date = trade.exit_time.strftime("%Y-%m-%d")
            if trade_date not in self.daily_returns:
                self.daily_returns[trade_date] = 0.0
            self.daily_returns[trade_date] += trade.pnl_usdt

            # Update running statistics
            self._update_daily_stats(trade)
            self._update_weekly_stats(trade)
            self._update_monthly_stats(trade)

            logger.debug(
                "Added trade: %s %s, P&L: %.2f USDT, Balance: %.2f USDT",
                trade.symbol,
                trade.direction,
                trade.pnl_usdt,
                self.running_balance,
            )

        except Exception as e:
            logger.error("Error adding trade to performance monitor: %s", str(e))
            raise

    def calculate_current_metrics(self) -> PerformanceMetrics:
        """
        Calculate current performance metrics based on all trades.

        Returns:
            PerformanceMetrics object with current statistics
        """
        try:
            if not self.trades:
                return PerformanceMetrics(
                    total_trades=0,
                    winning_trades=0,
                    losing_trades=0,
                    win_rate=0.0,
                    average_win=0.0,
                    average_loss=0.0,
                    profit_factor=0.0,
                    max_drawdown=0.0,
                    sharpe_ratio=0.0,
                    total_return=0.0,
                )

            # Basic trade statistics
            total_trades = len(self.trades)
            winning_trades = len([t for t in self.trades if t.pnl_usdt > 0])
            losing_trades = len([t for t in self.trades if t.pnl_usdt < 0])

            # Win rate
            win_rate = winning_trades / total_trades if total_trades > 0 else 0.0

            # Average win/loss
            wins = [t.pnl_usdt for t in self.trades if t.pnl_usdt > 0]
            losses = [abs(t.pnl_usdt) for t in self.trades if t.pnl_usdt < 0]

            average_win = np.mean(wins) if wins else 0.0
            average_loss = np.mean(losses) if losses else 0.0

            # Profit factor
            total_wins = sum(wins) if wins else 0.0
            total_losses = sum(losses) if losses else 0.0
            profit_factor = (
                total_wins / total_losses if total_losses > 0 else float("inf")
            )

            # Total return
            initial_balance = 10000.0
            total_return = (self.running_balance - initial_balance) / initial_balance

            # Sharpe ratio
            sharpe_ratio = self._calculate_sharpe_ratio()

            return PerformanceMetrics(
                total_trades=total_trades,
                winning_trades=winning_trades,
                losing_trades=losing_trades,
                win_rate=win_rate,
                average_win=average_win,
                average_loss=average_loss,
                profit_factor=profit_factor,
                max_drawdown=self.max_drawdown,
                sharpe_ratio=sharpe_ratio,
                total_return=total_return,
            )

        except Exception as e:
            logger.error("Error calculating performance metrics: %s", str(e))
            raise

    def get_daily_stats(self, date: datetime) -> Optional[Dict]:
        """
        Get daily statistics for a specific date.

        Args:
            date: The date to get statistics for

        Returns:
            Dictionary with daily statistics or None if no data
        """
        date_str = date.strftime("%Y-%m-%d")
        return self.daily_stats.get(date_str)

    def get_weekly_stats(self, year: int, week: int) -> Optional[Dict]:
        """
        Get weekly statistics for a specific week.

        Args:
            year: Year
            week: Week number

        Returns:
            Dictionary with weekly statistics or None if no data
        """
        week_key = f"{year}-W{week:02d}"
        return self.weekly_stats.get(week_key)

    def get_monthly_stats(self, year: int, month: int) -> Optional[Dict]:
        """
        Get monthly statistics for a specific month.

        Args:
            year: Year
            month: Month number

        Returns:
            Dictionary with monthly statistics or None if no data
        """
        month_key = f"{year}-{month:02d}"
        return self.monthly_stats.get(month_key)

    def get_recent_performance(self, days: int = 30) -> Dict:
        """
        Get performance metrics for the recent period.

        Args:
            days: Number of recent days to analyze

        Returns:
            Dictionary with recent performance metrics
        """
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            recent_trades = [t for t in self.trades if t.exit_time >= cutoff_date]

            if not recent_trades:
                return {
                    "period_days": days,
                    "total_trades": 0,
                    "total_pnl": 0.0,
                    "win_rate": 0.0,
                    "average_daily_return": 0.0,
                    "volatility": 0.0,
                    "max_drawdown": 0.0,
                }

            # Calculate metrics for recent period
            total_trades = len(recent_trades)
            winning_trades = len([t for t in recent_trades if t.pnl_usdt > 0])
            total_pnl = sum(t.pnl_usdt for t in recent_trades)
            win_rate = winning_trades / total_trades

            # Daily returns for the period
            recent_daily_returns = []
            for i in range(days):
                date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
                daily_return = self.daily_returns.get(date, 0.0)
                recent_daily_returns.append(daily_return)

            average_daily_return = np.mean(recent_daily_returns)
            volatility = (
                np.std(recent_daily_returns) if len(recent_daily_returns) > 1 else 0.0
            )

            # Calculate max drawdown for the period
            period_max_drawdown = self._calculate_period_drawdown(recent_trades)

            return {
                "period_days": days,
                "total_trades": total_trades,
                "total_pnl": total_pnl,
                "win_rate": win_rate,
                "average_daily_return": average_daily_return,
                "volatility": volatility,
                "max_drawdown": period_max_drawdown,
            }

        except Exception as e:
            logger.error("Error calculating recent performance: %s", str(e))
            raise

    def is_performance_degrading(
        self, lookback_days: int = 30, threshold: float = 0.1
    ) -> bool:
        """
        Check if performance is degrading compared to historical average.

        Args:
            lookback_days: Number of days to look back for comparison
            threshold: Threshold for performance degradation (10% by default)

        Returns:
            True if performance is degrading, False otherwise
        """
        try:
            if len(self.trades) < 20:  # Need minimum trades for comparison
                return False

            recent_performance = self.get_recent_performance(lookback_days)
            overall_metrics = self.calculate_current_metrics()

            # Compare recent win rate to overall win rate
            win_rate_degradation = (
                overall_metrics.win_rate - recent_performance["win_rate"]
            ) / overall_metrics.win_rate

            # Compare recent average daily return to overall performance
            overall_daily_return = overall_metrics.total_return / len(
                set(t.exit_time.strftime("%Y-%m-%d") for t in self.trades)
            )
            daily_return_degradation = (
                (overall_daily_return - recent_performance["average_daily_return"])
                / abs(overall_daily_return)
                if overall_daily_return != 0
                else 0
            )

            # Check if either metric has degraded beyond threshold
            is_degrading = (
                win_rate_degradation > threshold or daily_return_degradation > threshold
            )

            if is_degrading:
                logger.warning(
                    "Performance degradation detected - Win rate: %.2f%%, Daily return: %.2f%%",
                    win_rate_degradation * 100,
                    daily_return_degradation * 100,
                )

            return is_degrading

        except Exception as e:
            logger.error("Error checking performance degradation: %s", str(e))
            return False

    def get_drawdown_periods(self) -> List[Dict]:
        """
        Get all significant drawdown periods.

        Returns:
            List of dictionaries with drawdown period information
        """
        try:
            drawdown_periods = []
            current_period = None
            running_balance = 10000.0
            peak_balance = running_balance

            for trade in self.trades:
                running_balance += trade.pnl_usdt

                if running_balance > peak_balance:
                    # End of drawdown period
                    if current_period:
                        current_period["end_date"] = trade.exit_time
                        current_period["recovery_date"] = trade.exit_time
                        current_period["duration"] = (
                            current_period["end_date"] - current_period["start_date"]
                        )
                        drawdown_periods.append(current_period)
                        current_period = None

                    peak_balance = running_balance
                else:
                    # In drawdown
                    drawdown = (peak_balance - running_balance) / peak_balance

                    if drawdown > 0.05:  # Only track drawdowns > 5%
                        if not current_period:
                            current_period = {
                                "start_date": trade.exit_time,
                                "start_balance": peak_balance,
                                "max_drawdown": drawdown,
                                "end_date": None,
                                "recovery_date": None,
                                "duration": None,
                            }
                        else:
                            current_period["max_drawdown"] = max(
                                current_period["max_drawdown"], drawdown
                            )
                            current_period["end_date"] = trade.exit_time

            # Handle ongoing drawdown
            if current_period and not current_period["recovery_date"]:
                current_period["end_date"] = datetime.now()
                current_period["duration"] = (
                    current_period["end_date"] - current_period["start_date"]
                )
                drawdown_periods.append(current_period)

            return drawdown_periods

        except Exception as e:
            logger.error("Error calculating drawdown periods: %s", str(e))
            return []

    def _calculate_sharpe_ratio(self) -> float:
        """Calculate the Sharpe ratio based on daily returns."""
        try:
            if len(self.daily_returns) < 2:
                return 0.0

            daily_returns_list = list(self.daily_returns.values())

            # Convert to percentage returns
            balance_series = []
            running_bal = 10000.0
            for daily_return in daily_returns_list:
                running_bal += daily_return
                balance_series.append(running_bal)

            # Calculate daily percentage returns
            pct_returns = []
            for i in range(1, len(balance_series)):
                pct_return = (
                    balance_series[i] - balance_series[i - 1]
                ) / balance_series[i - 1]
                pct_returns.append(pct_return)

            if not pct_returns:
                return 0.0

            # Calculate Sharpe ratio
            mean_return = np.mean(pct_returns)
            std_return = np.std(pct_returns)

            if std_return == 0:
                return 0.0

            # Annualize (assuming 252 trading days)
            daily_risk_free = self.risk_free_rate / 252
            sharpe_ratio = (mean_return - daily_risk_free) / std_return * np.sqrt(252)

            return sharpe_ratio

        except Exception as e:
            logger.error("Error calculating Sharpe ratio: %s", str(e))
            return 0.0

    def _calculate_period_drawdown(self, trades: List[CompletedTrade]) -> float:
        """Calculate maximum drawdown for a specific period."""
        try:
            if not trades:
                return 0.0

            # Sort trades by exit time
            sorted_trades = sorted(trades, key=lambda t: t.exit_time)

            # Calculate running balance and drawdown
            running_balance = 10000.0  # Assume starting balance
            peak_balance = running_balance
            max_drawdown = 0.0

            for trade in sorted_trades:
                running_balance += trade.pnl_usdt

                if running_balance > peak_balance:
                    peak_balance = running_balance
                else:
                    drawdown = (peak_balance - running_balance) / peak_balance
                    max_drawdown = max(max_drawdown, drawdown)

            return max_drawdown

        except Exception as e:
            logger.error("Error calculating period drawdown: %s", str(e))
            return 0.0

    def _update_daily_stats(self, trade: CompletedTrade) -> None:
        """Update daily statistics with a new trade."""
        try:
            date_str = trade.exit_time.strftime("%Y-%m-%d")

            if date_str not in self.daily_stats:
                self.daily_stats[date_str] = {
                    "date": trade.exit_time.date(),
                    "total_trades": 0,
                    "winning_trades": 0,
                    "losing_trades": 0,
                    "total_pnl": 0.0,
                    "largest_win": 0.0,
                    "largest_loss": 0.0,
                    "win_rate": 0.0,
                }

            stats = self.daily_stats[date_str]
            stats["total_trades"] += 1
            stats["total_pnl"] += trade.pnl_usdt

            if trade.pnl_usdt > 0:
                stats["winning_trades"] += 1
                stats["largest_win"] = max(stats["largest_win"], trade.pnl_usdt)
            else:
                stats["losing_trades"] += 1
                stats["largest_loss"] = min(stats["largest_loss"], trade.pnl_usdt)

            stats["win_rate"] = stats["winning_trades"] / stats["total_trades"]

        except Exception as e:
            logger.error("Error updating daily stats: %s", str(e))

    def _update_weekly_stats(self, trade: CompletedTrade) -> None:
        """Update weekly statistics with a new trade."""
        try:
            year, week, _ = trade.exit_time.isocalendar()
            week_key = f"{year}-W{week:02d}"

            if week_key not in self.weekly_stats:
                self.weekly_stats[week_key] = {
                    "year": year,
                    "week": week,
                    "total_trades": 0,
                    "winning_trades": 0,
                    "losing_trades": 0,
                    "total_pnl": 0.0,
                    "win_rate": 0.0,
                }

            stats = self.weekly_stats[week_key]
            stats["total_trades"] += 1
            stats["total_pnl"] += trade.pnl_usdt

            if trade.pnl_usdt > 0:
                stats["winning_trades"] += 1
            else:
                stats["losing_trades"] += 1

            stats["win_rate"] = stats["winning_trades"] / stats["total_trades"]

        except Exception as e:
            logger.error("Error updating weekly stats: %s", str(e))

    def _update_monthly_stats(self, trade: CompletedTrade) -> None:
        """Update monthly statistics with a new trade."""
        try:
            month_key = trade.exit_time.strftime("%Y-%m")

            if month_key not in self.monthly_stats:
                self.monthly_stats[month_key] = {
                    "year": trade.exit_time.year,
                    "month": trade.exit_time.month,
                    "total_trades": 0,
                    "winning_trades": 0,
                    "losing_trades": 0,
                    "total_pnl": 0.0,
                    "win_rate": 0.0,
                }

            stats = self.monthly_stats[month_key]
            stats["total_trades"] += 1
            stats["total_pnl"] += trade.pnl_usdt

            if trade.pnl_usdt > 0:
                stats["winning_trades"] += 1
            else:
                stats["losing_trades"] += 1

            stats["win_rate"] = stats["winning_trades"] / stats["total_trades"]

        except Exception as e:
            logger.error("Error updating monthly stats: %s", str(e))
