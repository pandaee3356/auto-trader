"""
Integration tests for the TradeLogger class with actual Google Sheets API.

These tests require valid Google Sheets credentials and will create/modify
actual spreadsheets. They should be run separately from unit tests.
"""

import os
from datetime import datetime, timedelta

import pytest

from src.config import TradingConfig
from src.models.data_models import CompletedTrade, TradingSignal
from src.services.trade_logger import TradeLogger


@pytest.mark.integration
@pytest.mark.skipif(
    not os.path.exists("credentials.json"),
    reason="Google Sheets credentials not available"
)
class TestTradeLoggerIntegration:
    """Integration tests for TradeLogger with actual Google Sheets API."""

    @pytest.fixture(scope="class")
    def config(self):
        """Create a test configuration with real credentials."""
        return TradingConfig(
            google_sheets_credentials="credentials.json"
        )

    @pytest.fixture(scope="class")
    def trade_logger(self, config):
        """Create a TradeLogger instance for integration testing."""
        logger = TradeLogger(config)
        # Use a test spreadsheet name to avoid conflicts
        logger.initialize_spreadsheet("Trading System Test Log")
        yield logger
        logger.close()

    @pytest.fixture
    def sample_signal(self):
        """Create a sample trading signal for testing."""
        return TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=45000.0,
            stop_loss=43000.0,
            take_profit=[47000.0, 49000.0],
            position_size=0.1,
            confidence=0.85,
            timestamp=datetime.now(),
            reason="Integration test signal - SMA divergence bullish",
            timeframe_analysis={"4h": "bullish", "1h": "pullback_detected"}
        )

    @pytest.fixture
    def sample_trade(self):
        """Create a sample completed trade for testing."""
        entry_time = datetime.now() - timedelta(hours=2)
        exit_time = datetime.now()
        
        return CompletedTrade(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=45000.0,
            exit_price=47000.0,
            position_size=0.1,
            pnl_usdt=200.0,
            pnl_percentage=4.44,
            duration=exit_time - entry_time,
            exit_reason="Take profit 1 hit",
            entry_time=entry_time,
            exit_time=exit_time
        )

    def test_connection_and_authentication(self, trade_logger):
        """Test that we can connect and authenticate with Google Sheets API."""
        assert trade_logger.test_connection() is True
        assert trade_logger.client is not None
        assert trade_logger.spreadsheet is not None

    def test_spreadsheet_initialization(self, trade_logger):
        """Test that all required worksheets are created."""
        expected_worksheets = [
            "Trade Signals", 
            "Trade Results", 
            "Daily Summary", 
            "Performance Metrics"
        ]
        
        for worksheet_name in expected_worksheets:
            assert worksheet_name in trade_logger.worksheets
            worksheet = trade_logger.worksheets[worksheet_name]
            assert worksheet is not None
            
            # Verify headers exist
            headers = worksheet.row_values(1)
            assert len(headers) > 0

    def test_log_trade_signal_integration(self, trade_logger, sample_signal):
        """Test logging a trade signal to actual Google Sheets."""
        # Log the signal
        result = trade_logger.log_trade_signal(sample_signal)
        assert result is True
        
        # Verify it was logged by retrieving recent signals
        recent_signals = trade_logger.get_recent_signals(1)
        assert len(recent_signals) >= 1
        
        # Check the most recent signal
        latest_signal = recent_signals[-1]
        assert latest_signal["Symbol"] == sample_signal.symbol
        assert latest_signal["Direction"] == sample_signal.direction
        assert float(latest_signal["Entry Price"]) == sample_signal.entry_price

    def test_log_trade_result_integration(self, trade_logger, sample_trade):
        """Test logging a trade result to actual Google Sheets."""
        # Log the trade result
        result = trade_logger.log_trade_result(sample_trade, "TEST_TRADE_001")
        assert result is True
        
        # Verify it was logged by getting trade statistics
        stats = trade_logger.get_trade_statistics(1)  # Last 1 day
        assert stats["total_trades"] >= 1

    def test_log_daily_summary_integration(self, trade_logger):
        """Test logging daily summary to actual Google Sheets."""
        summary_data = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_signals": 5,
            "trades_executed": 3,
            "winning_trades": 2,
            "losing_trades": 1,
            "total_pnl_usdt": 350.0,
            "win_rate": 66.67,
            "largest_win": 200.0,
            "largest_loss": -50.0,
            "max_drawdown": 0.03,
            "notes": "Integration test daily summary"
        }
        
        result = trade_logger.log_daily_summary(summary_data)
        assert result is True

    def test_log_performance_metrics_integration(self, trade_logger):
        """Test logging performance metrics to actual Google Sheets."""
        metrics_data = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_trades": 15,
            "win_rate": 73.33,
            "profit_factor": 2.8,
            "average_win": 180.0,
            "average_loss": -65.0,
            "max_drawdown": 0.08,
            "sharpe_ratio": 2.1,
            "total_return": 0.18,
            "account_balance": 11800.0
        }
        
        result = trade_logger.log_performance_metrics(metrics_data)
        assert result is True

    def test_update_signal_status_integration(self, trade_logger, sample_signal):
        """Test updating signal status in actual Google Sheets."""
        # First log a signal
        result = trade_logger.log_trade_signal(sample_signal)
        assert result is True
        
        # Then update its status
        result = trade_logger.update_signal_status(
            sample_signal.timestamp, 
            sample_signal.symbol, 
            "Executed"
        )
        assert result is True

    def test_get_trade_statistics_integration(self, trade_logger):
        """Test getting trade statistics from actual Google Sheets."""
        stats = trade_logger.get_trade_statistics(30)
        
        # Should return valid statistics structure
        assert "total_trades" in stats
        assert "winning_trades" in stats
        assert "losing_trades" in stats
        assert "win_rate" in stats
        assert "total_pnl" in stats
        
        # Values should be non-negative
        assert stats["total_trades"] >= 0
        assert stats["winning_trades"] >= 0
        assert stats["losing_trades"] >= 0
        assert stats["win_rate"] >= 0.0

    def test_error_handling_with_invalid_data(self, trade_logger):
        """Test error handling with invalid data."""
        # Try to log with uninitialized spreadsheet
        original_spreadsheet = trade_logger.spreadsheet
        trade_logger.spreadsheet = None
        
        invalid_signal = TradingSignal(
            symbol="INVALID",
            direction="BUY",
            entry_price=100.0,
            stop_loss=95.0,
            take_profit=[105.0],
            position_size=1.0,
            confidence=0.5,
            timestamp=datetime.now(),
            reason="Invalid test"
        )
        
        result = trade_logger.log_trade_signal(invalid_signal)
        assert result is False
        
        # Restore spreadsheet
        trade_logger.spreadsheet = original_spreadsheet

    def test_retry_mechanism_integration(self, trade_logger):
        """Test that retry mechanism works with actual API calls."""
        # This test verifies that the retry mechanism doesn't interfere
        # with normal operations
        sample_data = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_signals": 1,
            "trades_executed": 1,
            "winning_trades": 1,
            "losing_trades": 0,
            "total_pnl_usdt": 100.0,
            "win_rate": 100.0,
            "largest_win": 100.0,
            "largest_loss": 0.0,
            "max_drawdown": 0.0,
            "notes": "Retry mechanism test"
        }
        
        # This should succeed without retries
        result = trade_logger.log_daily_summary(sample_data)
        assert result is True

    def test_comprehensive_workflow_integration(self, trade_logger):
        """Test a complete workflow from signal to trade result."""
        # 1. Log a trade signal
        signal = TradingSignal(
            symbol="ETHUSDT",
            direction="SELL",
            entry_price=3000.0,
            stop_loss=3100.0,
            take_profit=[2900.0, 2800.0],
            position_size=0.5,
            confidence=0.9,
            timestamp=datetime.now(),
            reason="Comprehensive workflow test - bearish signal"
        )
        
        signal_result = trade_logger.log_trade_signal(signal)
        assert signal_result is True
        
        # 2. Update signal status to executed
        status_result = trade_logger.update_signal_status(
            signal.timestamp, signal.symbol, "Executed"
        )
        assert status_result is True
        
        # 3. Log the completed trade
        entry_time = signal.timestamp
        exit_time = entry_time + timedelta(hours=1, minutes=30)
        
        trade = CompletedTrade(
            symbol=signal.symbol,
            direction=signal.direction,
            entry_price=signal.entry_price,
            exit_price=2900.0,  # Hit first take profit
            position_size=signal.position_size,
            pnl_usdt=50.0,  # (3000 - 2900) * 0.5 = 50
            pnl_percentage=1.67,
            duration=exit_time - entry_time,
            exit_reason="Take profit 1 hit",
            entry_time=entry_time,
            exit_time=exit_time
        )
        
        trade_result = trade_logger.log_trade_result(trade, "WORKFLOW_TEST_001")
        assert trade_result is True
        
        # 4. Verify the data was logged correctly
        recent_signals = trade_logger.get_recent_signals(1)
        assert len(recent_signals) >= 1
        
        stats = trade_logger.get_trade_statistics(1)
        assert stats["total_trades"] >= 1


# Helper function to run integration tests manually
def run_integration_tests():
    """
    Helper function to run integration tests manually.
    
    This requires:
    1. Valid Google Sheets credentials in 'credentials.json'
    2. Internet connection
    3. Google Sheets API enabled
    """
    import subprocess
    import sys
    
    try:
        result = subprocess.run([
            sys.executable, "-m", "pytest", 
            "tests/test_trade_logger_integration.py", 
            "-v", "-m", "integration"
        ], capture_output=True, text=True)
        
        print("Integration Test Results:")
        print("STDOUT:", result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr)
        print("Return code:", result.returncode)
        
        return result.returncode == 0
        
    except Exception as e:
        print(f"Error running integration tests: {e}")
        return False


if __name__ == "__main__":
    # Run integration tests if called directly
    success = run_integration_tests()
    exit(0 if success else 1)    exit(0 if success else 1)