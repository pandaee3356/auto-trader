"""
Unit tests for data models in the SMA divergence trading system.
"""

from datetime import datetime, timedelta

import pandas as pd
import pytest

from src.models.data_models import (
    CompletedTrade,
    DailySummary,
    MarketData,
    PerformanceMetrics,
    Position,
    TradingSignal,
)


class TestTradingSignal:
    """Test cases for TradingSignal data model."""

    def test_valid_buy_signal(self):
        """Test creation of a valid BUY signal."""
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=49000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.8,
            timestamp=datetime.now(),
            reason="SMA divergence bullish trend",
            timeframe_analysis={"4h": "bullish", "1h": "pullback"},
        )

        assert signal.symbol == "BTCUSDT"
        assert signal.direction == "BUY"
        assert signal.entry_price == 50000.0

    def test_valid_sell_signal(self):
        """Test creation of a valid SELL signal."""
        signal = TradingSignal(
            symbol="ETHUSDT",
            direction="SELL",
            entry_price=3000.0,
            stop_loss=3100.0,
            take_profit=[2800.0, 2600.0],
            position_size=1.0,
            confidence=0.75,
            timestamp=datetime.now(),
            reason="SMA divergence bearish trend",
        )

        assert signal.symbol == "ETHUSDT"
        assert signal.direction == "SELL"
        assert signal.entry_price == 3000.0

    def test_invalid_symbol(self):
        """Test validation of invalid symbol."""
        with pytest.raises(ValueError, match="Symbol must be a non-empty string"):
            TradingSignal(
                symbol="",
                direction="BUY",
                entry_price=50000.0,
                stop_loss=49000.0,
                take_profit=[52000.0],
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_direction(self):
        """Test validation of invalid direction."""
        with pytest.raises(ValueError, match="Direction must be 'BUY' or 'SELL'"):
            TradingSignal(
                symbol="BTCUSDT",
                direction="HOLD",
                entry_price=50000.0,
                stop_loss=49000.0,
                take_profit=[52000.0],
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_entry_price(self):
        """Test validation of invalid entry price."""
        with pytest.raises(ValueError, match="Entry price must be positive"):
            TradingSignal(
                symbol="BTCUSDT",
                direction="BUY",
                entry_price=-50000.0,
                stop_loss=49000.0,
                take_profit=[52000.0],
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_stop_loss_buy(self):
        """Test validation of invalid stop loss for BUY signal."""
        with pytest.raises(
            ValueError, match="For BUY signals, stop loss must be below entry price"
        ):
            TradingSignal(
                symbol="BTCUSDT",
                direction="BUY",
                entry_price=50000.0,
                stop_loss=51000.0,  # Above entry price
                take_profit=[52000.0],
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_stop_loss_sell(self):
        """Test validation of invalid stop loss for SELL signal."""
        with pytest.raises(
            ValueError, match="For SELL signals, stop loss must be above entry price"
        ):
            TradingSignal(
                symbol="BTCUSDT",
                direction="SELL",
                entry_price=50000.0,
                stop_loss=49000.0,  # Below entry price
                take_profit=[48000.0],
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_take_profit_buy(self):
        """Test validation of invalid take profit for BUY signal."""
        with pytest.raises(
            ValueError,
            match="For BUY signals, take profit levels must be above entry price",
        ):
            TradingSignal(
                symbol="BTCUSDT",
                direction="BUY",
                entry_price=50000.0,
                stop_loss=49000.0,
                take_profit=[48000.0],  # Below entry price
                position_size=0.1,
                confidence=0.8,
                timestamp=datetime.now(),
                reason="Test",
            )

    def test_invalid_confidence(self):
        """Test validation of invalid confidence."""
        with pytest.raises(ValueError, match="Confidence must be between 0 and 1"):
            TradingSignal(
                symbol="BTCUSDT",
                direction="BUY",
                entry_price=50000.0,
                stop_loss=49000.0,
                take_profit=[52000.0],
                position_size=0.1,
                confidence=1.5,  # Above 1
                timestamp=datetime.now(),
                reason="Test",
            )


class TestPosition:
    """Test cases for Position data model."""

    def test_valid_position(self):
        """Test creation of a valid position."""
        position = Position(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=49000.0,
            take_profit=[52000.0, 54000.0],
            entry_time=datetime.now(),
        )

        assert position.symbol == "BTCUSDT"
        assert position.unrealized_pnl == 0.0

    def test_update_unrealized_pnl_buy(self):
        """Test updating unrealized P&L for BUY position."""
        position = Position(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=49000.0,
            take_profit=[52000.0],
            entry_time=datetime.now(),
        )

        # Price goes up - profit
        position.update_unrealized_pnl(51000.0)
        assert position.unrealized_pnl == 100.0  # (51000 - 50000) * 0.1

        # Price goes down - loss
        position.update_unrealized_pnl(49000.0)
        assert position.unrealized_pnl == -100.0  # (49000 - 50000) * 0.1

    def test_update_unrealized_pnl_sell(self):
        """Test updating unrealized P&L for SELL position."""
        position = Position(
            symbol="BTCUSDT",
            direction="SELL",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=51000.0,
            take_profit=[49000.0],
            entry_time=datetime.now(),
        )

        # Price goes down - profit
        position.update_unrealized_pnl(49000.0)
        assert position.unrealized_pnl == 100.0  # (50000 - 49000) * 0.1

        # Price goes up - loss
        position.update_unrealized_pnl(51000.0)
        assert position.unrealized_pnl == -100.0  # (50000 - 51000) * 0.1

    def test_invalid_current_price(self):
        """Test validation of invalid current price."""
        position = Position(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=49000.0,
            take_profit=[52000.0],
            entry_time=datetime.now(),
        )

        with pytest.raises(ValueError, match="Current price must be positive"):
            position.update_unrealized_pnl(-1000.0)


class TestCompletedTrade:
    """Test cases for CompletedTrade data model."""

    def test_valid_completed_trade(self):
        """Test creation of a valid completed trade."""
        entry_time = datetime.now()
        exit_time = entry_time + timedelta(hours=2)

        trade = CompletedTrade(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            exit_price=52000.0,
            position_size=0.1,
            pnl_usdt=200.0,
            pnl_percentage=4.0,
            duration=timedelta(hours=2),
            exit_reason="Take profit hit",
            entry_time=entry_time,
            exit_time=exit_time,
        )

        assert trade.symbol == "BTCUSDT"
        assert trade.pnl_usdt == 200.0

    def test_from_position_buy(self):
        """Test creating CompletedTrade from Position for BUY."""
        entry_time = datetime.now()
        position = Position(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=49000.0,
            take_profit=[52000.0],
            entry_time=entry_time,
        )

        exit_time = entry_time + timedelta(hours=1)
        trade = CompletedTrade.from_position(
            position=position,
            exit_price=52000.0,
            exit_time=exit_time,
            exit_reason="Take profit",
        )

        assert trade.pnl_usdt == 200.0  # (52000 - 50000) * 0.1
        assert trade.pnl_percentage == 4.0  # 200 / (50000 * 0.1) * 100
        assert trade.duration == timedelta(hours=1)

    def test_from_position_sell(self):
        """Test creating CompletedTrade from Position for SELL."""
        entry_time = datetime.now()
        position = Position(
            symbol="BTCUSDT",
            direction="SELL",
            entry_price=50000.0,
            position_size=0.1,
            stop_loss=51000.0,
            take_profit=[49000.0],
            entry_time=entry_time,
        )

        exit_time = entry_time + timedelta(hours=1)
        trade = CompletedTrade.from_position(
            position=position,
            exit_price=49000.0,
            exit_time=exit_time,
            exit_reason="Take profit",
        )

        assert trade.pnl_usdt == 100.0  # (50000 - 49000) * 0.1
        assert trade.pnl_percentage == 2.0  # 100 / (50000 * 0.1) * 100

    def test_invalid_exit_time(self):
        """Test validation of invalid exit time."""
        entry_time = datetime.now()
        exit_time = entry_time - timedelta(hours=1)  # Before entry time

        with pytest.raises(ValueError, match="Exit time must be after entry time"):
            CompletedTrade(
                symbol="BTCUSDT",
                direction="BUY",
                entry_price=50000.0,
                exit_price=52000.0,
                position_size=0.1,
                pnl_usdt=200.0,
                pnl_percentage=4.0,
                duration=timedelta(hours=2),
                exit_reason="Take profit hit",
                entry_time=entry_time,
                exit_time=exit_time,
            )


class TestMarketData:
    """Test cases for MarketData data model."""

    def test_valid_market_data(self):
        """Test creation of valid market data."""
        timestamps = [datetime.now() + timedelta(minutes=i) for i in range(3)]

        market_data = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[50000.0, 50100.0, 50200.0],
            high=[50200.0, 50300.0, 50400.0],
            low=[49800.0, 49900.0, 50000.0],
            close=[50100.0, 50200.0, 50300.0],
            volume=[100.0, 150.0, 120.0],
            timestamp=timestamps,
        )

        assert market_data.symbol == "BTCUSDT"
        assert len(market_data.open) == 3

    def test_invalid_ohlc_relationship(self):
        """Test validation of invalid OHLC relationships."""
        timestamps = [datetime.now() + timedelta(minutes=i) for i in range(2)]

        with pytest.raises(ValueError, match="Invalid OHLC data"):
            MarketData(
                symbol="BTCUSDT",
                timeframe="1h",
                open=[50000.0, 50100.0],
                high=[49000.0, 50300.0],  # High below open
                low=[49800.0, 49900.0],
                close=[50100.0, 50200.0],
                volume=[100.0, 150.0],
                timestamp=timestamps,
            )

    def test_mismatched_array_lengths(self):
        """Test validation of mismatched array lengths."""
        timestamps = [datetime.now() + timedelta(minutes=i) for i in range(2)]

        with pytest.raises(
            ValueError, match="All data arrays must have the same length"
        ):
            MarketData(
                symbol="BTCUSDT",
                timeframe="1h",
                open=[50000.0, 50100.0],
                high=[50200.0, 50300.0],
                low=[49800.0, 49900.0],
                close=[50100.0],  # Different length
                volume=[100.0, 150.0],
                timestamp=timestamps,
            )

    def test_invalid_timestamp_order(self):
        """Test validation of invalid timestamp order."""
        timestamps = [
            datetime.now() + timedelta(minutes=2),
            datetime.now() + timedelta(minutes=1),  # Out of order
        ]

        with pytest.raises(
            ValueError, match="Timestamps must be in chronological order"
        ):
            MarketData(
                symbol="BTCUSDT",
                timeframe="1h",
                open=[50000.0, 50100.0],
                high=[50200.0, 50300.0],
                low=[49800.0, 49900.0],
                close=[50100.0, 50200.0],
                volume=[100.0, 150.0],
                timestamp=timestamps,
            )

    def test_to_dataframe(self):
        """Test conversion to pandas DataFrame."""
        timestamps = [datetime.now() + timedelta(minutes=i) for i in range(2)]

        market_data = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[50000.0, 50100.0],
            high=[50200.0, 50300.0],
            low=[49800.0, 49900.0],
            close=[50100.0, 50200.0],
            volume=[100.0, 150.0],
            timestamp=timestamps,
        )

        df = market_data.to_dataframe()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert "open" in df.columns
        assert df.index.name == "timestamp"

    def test_from_dataframe(self):
        """Test creation from pandas DataFrame."""
        timestamps = [datetime.now() + timedelta(minutes=i) for i in range(2)]

        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": [50000.0, 50100.0],
            "high": [50200.0, 50300.0],
            "low": [49800.0, 49900.0],
            "close": [50100.0, 50200.0],
            "volume": [100.0, 150.0],
        }).set_index("timestamp")

        market_data = MarketData.from_dataframe(df, "BTCUSDT", "1h")

        assert market_data.symbol == "BTCUSDT"
        assert market_data.timeframe == "1h"
        assert len(market_data.open) == 2


class TestPerformanceMetrics:
    """Test cases for PerformanceMetrics data model."""

    def test_valid_performance_metrics(self):
        """Test creation of valid performance metrics."""
        metrics = PerformanceMetrics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            win_rate=0.6,
            average_win=150.0,
            average_loss=-75.0,
            profit_factor=2.0,
            max_drawdown=0.15,
            sharpe_ratio=1.5,
            total_return=0.25,
        )

        assert metrics.total_trades == 100
        assert metrics.win_rate == 0.6

    def test_invalid_trade_counts(self):
        """Test validation of invalid trade counts."""
        with pytest.raises(
            ValueError, match="Winning trades \\+ losing trades must equal total trades"
        ):
            PerformanceMetrics(
                total_trades=100,
                winning_trades=70,  # 70 + 40 != 100
                losing_trades=40,
                win_rate=0.6,
                average_win=150.0,
                average_loss=-75.0,
                profit_factor=2.0,
                max_drawdown=0.15,
                sharpe_ratio=1.5,
                total_return=0.25,
            )

    def test_invalid_win_rate(self):
        """Test validation of invalid win rate."""
        with pytest.raises(ValueError, match="Win rate must be between 0 and 1"):
            PerformanceMetrics(
                total_trades=100,
                winning_trades=60,
                losing_trades=40,
                win_rate=1.5,  # Above 1
                average_win=150.0,
                average_loss=-75.0,
                profit_factor=2.0,
                max_drawdown=0.15,
                sharpe_ratio=1.5,
                total_return=0.25,
            )


class TestDailySummary:
    """Test cases for DailySummary data model."""

    def test_valid_daily_summary(self):
        """Test creation of valid daily summary."""
        summary = DailySummary(
            date=datetime.now(),
            total_signals=10,
            trades_executed=5,
            winning_trades=3,
            losing_trades=2,
            total_pnl=250.0,
            win_rate=0.6,
            largest_win=200.0,
            largest_loss=-50.0,
        )

        assert summary.total_signals == 10
        assert summary.win_rate == 0.6

    def test_invalid_trade_execution_counts(self):
        """Test validation of invalid trade execution counts."""
        with pytest.raises(
            ValueError,
            match="Winning trades \\+ losing trades must equal trades executed",
        ):
            DailySummary(
                date=datetime.now(),
                total_signals=10,
                trades_executed=5,
                winning_trades=4,  # 4 + 2 != 5
                losing_trades=2,
                total_pnl=250.0,
                win_rate=0.6,
                largest_win=200.0,
                largest_loss=-50.0,
            )
