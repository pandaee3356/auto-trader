"""
Integration tests for the NotificationManager class with actual Telegram Bot API.

These tests require valid Telegram bot credentials and will send actual messages.
They should be run separately from unit tests.
"""

import os
from datetime import datetime, timedelta

import pytest

from src.config import TradingConfig
from src.models.data_models import CompletedTrade, TradingSignal
from src.services.notification_manager import (NotificationManager,
                                               NotificationPriority)


@pytest.mark.integration
@pytest.mark.skipif(
    not (os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")),
    reason="Telegram bot credentials not available"
)
class TestNotificationManagerIntegration:
    """Integration tests for NotificationManager with actual Telegram Bot API."""

    @pytest.fixture(scope="class")
    def config(self):
        """Create a test configuration with real credentials."""
        return TradingConfig(
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID")
        )

    @pytest.fixture(scope="class")
    def notification_manager(self, config):
        """Create a NotificationManager instance for integration testing."""
        manager = NotificationManager(config)
        yield manager
        manager.close()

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
            timeframe_analysis={"4h": "bullish_trend", "1h": "pullback_confirmed"}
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

    def test_connection_and_authentication(self, notification_manager):
        """Test that we can connect and authenticate with Telegram Bot API."""
        assert notification_manager.test_connection() is True

    def test_send_signal_notification_integration(self, notification_manager, sample_signal):
        """Test sending a trade signal notification to actual Telegram."""
        result = notification_manager.send_signal_notification(sample_signal)
        assert result is True

    def test_send_trade_result_notification_integration(self, notification_manager, sample_trade):
        """Test sending a trade result notification to actual Telegram."""
        result = notification_manager.send_trade_result_notification(sample_trade, "INTEGRATION_TEST_001")
        assert result is True

    def test_send_error_notification_integration(self, notification_manager):
        """Test sending an error notification to actual Telegram."""
        result = notification_manager.send_error_notification(
            "Integration test error message",
            "WARNING",
            {"component": "NotificationManager", "test_type": "integration"}
        )
        assert result is True

    def test_send_daily_summary_notification_integration(self, notification_manager):
        """Test sending a daily summary notification to actual Telegram."""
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
        
        result = notification_manager.send_daily_summary_notification(summary_data)
        assert result is True

    def test_send_system_status_notification_integration(self, notification_manager):
        """Test sending a system status notification to actual Telegram."""
        result = notification_manager.send_system_status_notification(
            "Integration test - System online",
            {"version": "1.0.0", "uptime": "2 hours", "test": "integration"}
        )
        assert result is True

    def test_send_custom_notification_integration(self, notification_manager):
        """Test sending a custom notification to actual Telegram."""
        result = notification_manager.send_custom_notification(
            "🧪 *Integration Test*\n\nThis is a custom notification message for testing purposes.",
            NotificationPriority.NORMAL
        )
        assert result is True

    def test_comprehensive_workflow_integration(self, notification_manager):
        """Test a complete notification workflow."""
        # 1. Send system startup notification
        startup_result = notification_manager.send_system_status_notification(
            "Trading system started - Integration test",
            {"mode": "integration_test", "timestamp": datetime.now().isoformat()}
        )
        assert startup_result is True

        # 2. Send a trade signal notification
        signal = TradingSignal(
            symbol="ETHUSDT",
            direction="SELL",
            entry_price=3000.0,
            stop_loss=3100.0,
            take_profit=[2900.0, 2800.0],
            position_size=0.5,
            confidence=0.9,
            timestamp=datetime.now(),
            reason="Integration workflow test - bearish signal"
        )
        
        signal_result = notification_manager.send_signal_notification(signal)
        assert signal_result is True

        # 3. Send a trade result notification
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
        
        trade_result = notification_manager.send_trade_result_notification(trade, "WORKFLOW_TEST_001")
        assert trade_result is True

        # 4. Send daily summary
        summary_data = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_signals": 1,
            "trades_executed": 1,
            "winning_trades": 1,
            "losing_trades": 0,
            "total_pnl_usdt": 50.0,
            "win_rate": 100.0,
            "largest_win": 50.0,
            "largest_loss": 0.0,
            "max_drawdown": 0.0,
            "notes": "Integration workflow test completed successfully"
        }
        
        summary_result = notification_manager.send_daily_summary_notification(summary_data)
        assert summary_result is True

    def test_rate_limiting_integration(self, notification_manager):
        """Test that rate limiting works with actual API calls."""
        import time

        # Send multiple messages quickly
        start_time = time.time()
        
        for i in range(3):
            result = notification_manager.send_custom_notification(
                f"Rate limiting test message {i + 1}/3",
                NotificationPriority.LOW
            )
            assert result is True
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Should take at least 0.2 seconds due to rate limiting (0.1s * 2 delays)
        assert duration >= 0.2

    def test_queue_status_integration(self, notification_manager):
        """Test getting queue status during integration test."""
        status = notification_manager.get_queue_status()
        
        assert "queue_size" in status
        assert "processor_running" in status
        assert "thread_alive" in status
        assert "last_send_time" in status
        
        assert status["processor_running"] is True
        assert status["thread_alive"] is True

    def test_error_handling_with_invalid_message(self, notification_manager):
        """Test error handling with potentially problematic message content."""
        # Test with very long message
        long_message = "A" * 5000  # Telegram has a 4096 character limit
        
        result = notification_manager.send_custom_notification(long_message)
        # This might fail due to message length, but should not crash
        assert isinstance(result, bool)

    def test_markdown_formatting_integration(self, notification_manager):
        """Test that Markdown formatting works correctly."""
        formatted_message = """
🧪 *Integration Test - Markdown Formatting*

*Bold text*
_Italic text_
`Code text`
[Link](https://example.com)

• Bullet point 1
• Bullet point 2

📊 *Table-like format:*
Symbol: BTCUSDT
Price: $45,000.00
Status: ✅ Active
"""
        
        result = notification_manager.send_custom_notification(formatted_message.strip())
        assert result is True


# Helper function to run integration tests manually
def run_integration_tests():
    """
    Helper function to run integration tests manually.
    
    This requires:
    1. Valid Telegram bot token in TELEGRAM_BOT_TOKEN environment variable
    2. Valid Telegram chat ID in TELEGRAM_CHAT_ID environment variable
    3. Internet connection
    """
    import subprocess
    import sys
    
    try:
        result = subprocess.run([
            sys.executable, "-m", "pytest", 
            "tests/test_notification_manager_integration.py", 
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