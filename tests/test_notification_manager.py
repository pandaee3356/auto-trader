"""
Unit tests for the NotificationManager class.

This module contains comprehensive tests for Telegram Bot API integration
including message formatting, queuing, and error handling.
"""

from datetime import datetime, timedelta
from queue import Queue
from unittest.mock import Mock, patch

import pytest
import requests

from src.config import TradingConfig
from src.models.data_models import CompletedTrade, TradingSignal
from src.services.notification_manager import (
    NotificationManager,
    NotificationMessage,
    NotificationPriority,
    NotificationType,
)


class TestNotificationManager:
    """Test cases for the NotificationManager class."""

    @pytest.fixture
    def config(self):
        """Create a test configuration."""
        return TradingConfig(
            telegram_bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
            telegram_chat_id="123456789",
        )

    @pytest.fixture
    def sample_signal(self):
        """Create a sample trading signal."""
        return TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=48000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.85,
            timestamp=datetime(2024, 1, 1, 12, 0, 0),
            reason="SMA divergence bullish signal",
            timeframe_analysis={"4h": "bullish", "1h": "pullback"},
        )

    @pytest.fixture
    def sample_trade(self):
        """Create a sample completed trade."""
        return CompletedTrade(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            exit_price=52000.0,
            position_size=0.1,
            pnl_usdt=200.0,
            pnl_percentage=4.0,
            duration=timedelta(hours=2),
            exit_reason="Take profit hit",
            entry_time=datetime(2024, 1, 1, 12, 0, 0),
            exit_time=datetime(2024, 1, 1, 14, 0, 0),
        )

    @patch("src.services.notification_manager.threading.Thread")
    def test_init_successful(self, mock_thread, config):
        """Test successful initialization."""
        mock_thread_instance = Mock()
        mock_thread.return_value = mock_thread_instance

        manager = NotificationManager(config)

        assert manager.config == config
        assert manager.bot_token == config.telegram_bot_token
        assert manager.chat_id == config.telegram_chat_id
        assert (
            manager.api_base_url
            == f"https://api.telegram.org/bot{config.telegram_bot_token}"
        )
        assert manager.timeout == 30
        assert manager.rate_limit_delay == 0.1
        assert manager.max_retries == 3
        assert isinstance(manager.message_queue, Queue)

        # Verify thread was started
        mock_thread.assert_called_once()
        mock_thread_instance.start.assert_called_once()

    def test_init_missing_bot_token(self):
        """Test initialization with missing bot token."""
        config = TradingConfig(telegram_bot_token="", telegram_chat_id="123456789")

        with pytest.raises(ValueError, match="Telegram bot token not configured"):
            NotificationManager(config)

    def test_init_missing_chat_id(self):
        """Test initialization with missing chat ID."""
        config = TradingConfig(
            telegram_bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
            telegram_chat_id="",
        )

        with pytest.raises(ValueError, match="Telegram chat ID not configured"):
            NotificationManager(config)

    def test_init_invalid_bot_token_format(self):
        """Test initialization with invalid bot token format."""
        config = TradingConfig(
            telegram_bot_token="invalid_token", telegram_chat_id="123456789"
        )

        with pytest.raises(ValueError, match="Invalid Telegram bot token format"):
            NotificationManager(config)

    def test_init_invalid_chat_id_format(self):
        """Test initialization with invalid chat ID format."""
        config = TradingConfig(
            telegram_bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
            telegram_chat_id="invalid_chat_id",
        )

        with pytest.raises(ValueError, match="Invalid Telegram chat ID format"):
            NotificationManager(config)

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.time.sleep")
    def test_respect_rate_limit(self, mock_sleep, mock_thread, config):
        """Test rate limiting functionality."""
        manager = NotificationManager(config)

        # First call should not sleep
        manager._respect_rate_limit()
        mock_sleep.assert_not_called()

        # Second call immediately after should sleep
        manager._respect_rate_limit()
        mock_sleep.assert_called_once()
        assert mock_sleep.call_args[0][0] > 0  # Sleep time should be positive

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_telegram_message_success(self, mock_post, mock_thread, config):
        """Test successful Telegram message sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager._send_telegram_message("Test message")

        assert result is True
        mock_post.assert_called_once()

        # Check request parameters
        call_args = mock_post.call_args
        assert call_args[0][0] == f"{manager.api_base_url}/sendMessage"
        assert call_args[1]["json"]["chat_id"] == config.telegram_chat_id
        assert call_args[1]["json"]["text"] == "Test message"
        assert call_args[1]["json"]["parse_mode"] == "Markdown"

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_telegram_message_failure(self, mock_post, mock_thread, config):
        """Test failed Telegram message sending."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Bad Request"
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager._send_telegram_message("Test message")

        assert result is False

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_telegram_message_exception(self, mock_post, mock_thread, config):
        """Test Telegram message sending with network exception."""
        mock_post.side_effect = requests.exceptions.RequestException("Network error")

        manager = NotificationManager(config)
        result = manager._send_telegram_message("Test message")

        assert result is False

    @patch("src.services.notification_manager.threading.Thread")
    def test_format_signal_notification(self, mock_thread, config, sample_signal):
        """Test signal notification formatting."""
        manager = NotificationManager(config)
        message = manager._format_signal_notification(sample_signal)

        assert "TRADE SIGNAL" in message
        assert "BTCUSDT" in message
        assert "BUY" in message
        assert "50,000.00" in message
        assert "48,000.00" in message
        assert "52,000.00" in message
        assert "54,000.00" in message
        assert "0.1000" in message
        assert "85.0%" in message
        assert "SMA divergence bullish signal" in message
        assert "2024-01-01 12:00:00" in message
        assert "4h: bullish" in message
        assert "1h: pullback" in message

    @patch("src.services.notification_manager.threading.Thread")
    def test_format_trade_result_notification(self, mock_thread, config, sample_trade):
        """Test trade result notification formatting."""
        manager = NotificationManager(config)
        message = manager._format_trade_result_notification(sample_trade, "TRADE_001")

        assert "TRADE CLOSED" in message
        assert "BTCUSDT" in message
        assert "BUY" in message
        assert "50,000.00" in message
        assert "52,000.00" in message
        assert "0.1000" in message
        assert "+200.00" in message
        assert "+4.00%" in message
        assert "2:00:00" in message
        assert "Take profit hit" in message
        assert "TRADE_001" in message

    @patch("src.services.notification_manager.threading.Thread")
    def test_format_error_notification(self, mock_thread, config):
        """Test error notification formatting."""
        manager = NotificationManager(config)
        details = {"component": "DataManager", "retry_count": 3}
        message = manager._format_error_notification(
            "Connection failed", "ERROR", details
        )

        assert "ERROR" in message
        assert "Connection failed" in message
        assert "component: DataManager" in message
        assert "retry_count: 3" in message
        assert datetime.now().strftime("%Y-%m-%d") in message

    @patch("src.services.notification_manager.threading.Thread")
    def test_format_daily_summary_notification(self, mock_thread, config):
        """Test daily summary notification formatting."""
        manager = NotificationManager(config)
        summary_data = {
            "date": "2024-01-01",
            "total_signals": 5,
            "trades_executed": 3,
            "winning_trades": 2,
            "losing_trades": 1,
            "total_pnl_usdt": 150.0,
            "win_rate": 66.7,
            "largest_win": 200.0,
            "largest_loss": -50.0,
            "max_drawdown": 0.05,
            "notes": "Good trading day",
        }

        message = manager._format_daily_summary_notification(summary_data)

        assert "DAILY SUMMARY" in message
        assert "2024-01-01" in message
        assert "5" in message  # total_signals
        assert "3" in message  # trades_executed
        assert "2" in message  # winning_trades
        assert "1" in message  # losing_trades
        assert "+150.00" in message  # total_pnl_usdt
        assert "66.7%" in message  # win_rate
        assert "200.00" in message  # largest_win
        assert "-50.00" in message  # largest_loss
        assert "5.0%" in message  # max_drawdown
        assert "Good trading day" in message

    @patch("src.services.notification_manager.threading.Thread")
    def test_format_system_status_notification(self, mock_thread, config):
        """Test system status notification formatting."""
        manager = NotificationManager(config)
        details = {"version": "1.0.0", "uptime": "2 hours"}
        message = manager._format_system_status_notification(
            "System started successfully", details
        )

        assert "SYSTEM STATUS" in message
        assert "System started successfully" in message
        assert "version: 1.0.0" in message
        assert "uptime: 2 hours" in message
        assert datetime.now().strftime("%Y-%m-%d") in message

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_signal_notification_success(
        self, mock_post, mock_thread, config, sample_signal
    ):
        """Test successful signal notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_signal_notification(sample_signal)

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_signal_notification_failure_queued(
        self, mock_post, mock_thread, config, sample_signal
    ):
        """Test signal notification failure and queuing."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Bad Request"
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_signal_notification(sample_signal)

        assert result is False
        assert manager.message_queue.qsize() == 1

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_trade_result_notification_success(
        self, mock_post, mock_thread, config, sample_trade
    ):
        """Test successful trade result notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_trade_result_notification(sample_trade, "TRADE_001")

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_error_notification_success(self, mock_post, mock_thread, config):
        """Test successful error notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_error_notification(
            "Test error", "ERROR", {"detail": "test"}
        )

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_daily_summary_notification_success(
        self, mock_post, mock_thread, config
    ):
        """Test successful daily summary notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        summary_data = {
            "date": "2024-01-01",
            "total_signals": 5,
            "trades_executed": 3,
            "total_pnl_usdt": 150.0,
        }

        manager = NotificationManager(config)
        result = manager.send_daily_summary_notification(summary_data)

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_system_status_notification_success(
        self, mock_post, mock_thread, config
    ):
        """Test successful system status notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_system_status_notification(
            "System online", {"uptime": "1 hour"}
        )

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.post")
    def test_send_custom_notification_success(self, mock_post, mock_thread, config):
        """Test successful custom notification sending."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.send_custom_notification(
            "Custom message", NotificationPriority.HIGH
        )

        assert result is True
        mock_post.assert_called_once()

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.get")
    def test_test_connection_success(self, mock_get, mock_thread, config):
        """Test successful connection test."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "ok": True,
            "result": {"username": "test_bot"},
        }
        mock_get.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.test_connection()

        assert result is True
        mock_get.assert_called_once_with(f"{manager.api_base_url}/getMe", timeout=30)

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.get")
    def test_test_connection_failure(self, mock_get, mock_thread, config):
        """Test connection test failure."""
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_get.return_value = mock_response

        manager = NotificationManager(config)
        result = manager.test_connection()

        assert result is False

    @patch("src.services.notification_manager.threading.Thread")
    @patch("src.services.notification_manager.requests.get")
    def test_test_connection_exception(self, mock_get, mock_thread, config):
        """Test connection test with exception."""
        mock_get.side_effect = requests.exceptions.RequestException("Network error")

        manager = NotificationManager(config)
        result = manager.test_connection()

        assert result is False

    @patch("src.services.notification_manager.threading.Thread")
    def test_get_queue_status(self, mock_thread, config):
        """Test getting queue status."""
        mock_thread_instance = Mock()
        mock_thread_instance.is_alive.return_value = True
        mock_thread.return_value = mock_thread_instance

        manager = NotificationManager(config)

        # Add a message to queue
        notification = NotificationMessage(
            NotificationType.SIGNAL, "test message", NotificationPriority.NORMAL
        )
        manager.message_queue.put(notification)

        status = manager.get_queue_status()

        assert status["queue_size"] == 1
        assert status["processor_running"] is True
        assert status["thread_alive"] is True
        assert "last_send_time" in status

    @patch("src.services.notification_manager.threading.Thread")
    def test_clear_queue(self, mock_thread, config):
        """Test clearing the message queue."""
        manager = NotificationManager(config)

        # Add messages to queue
        for i in range(3):
            notification = NotificationMessage(
                NotificationType.SIGNAL,
                f"test message {i}",
                NotificationPriority.NORMAL,
            )
            manager.message_queue.put(notification)

        assert manager.message_queue.qsize() == 3

        cleared_count = manager.clear_queue()

        assert cleared_count == 3
        assert manager.message_queue.qsize() == 0

    @patch("src.services.notification_manager.threading.Thread")
    def test_notification_message_creation(self, mock_thread):
        """Test NotificationMessage creation and properties."""
        timestamp = datetime.now()
        message = NotificationMessage(
            NotificationType.SIGNAL,
            "Test message",
            NotificationPriority.HIGH,
            {"key": "value"},
            timestamp,
        )

        assert message.message_type == NotificationType.SIGNAL
        assert message.content == "Test message"
        assert message.priority == NotificationPriority.HIGH
        assert message.data == {"key": "value"}
        assert message.timestamp == timestamp
        assert message.retry_count == 0
        assert message.max_retries == 3

    @patch("src.services.notification_manager.threading.Thread")
    def test_close(self, mock_thread, config):
        """Test closing the notification manager."""
        mock_thread_instance = Mock()
        mock_thread_instance.is_alive.return_value = True
        mock_thread.return_value = mock_thread_instance

        manager = NotificationManager(config)

        # Add a message to queue
        notification = NotificationMessage(
            NotificationType.SIGNAL, "test message", NotificationPriority.NORMAL
        )
        manager.message_queue.put(notification)

        manager.close()

        assert manager.queue_processor_running is False
        assert manager.message_queue.qsize() == 0
        mock_thread_instance.join.assert_called_once_with(timeout=5)

    def test_notification_type_enum(self):
        """Test NotificationType enum values."""
        assert NotificationType.SIGNAL.value == "signal"
        assert NotificationType.TRADE_RESULT.value == "trade_result"
        assert NotificationType.ERROR.value == "error"
        assert NotificationType.WARNING.value == "warning"
        assert NotificationType.DAILY_SUMMARY.value == "daily_summary"
        assert NotificationType.SYSTEM_STATUS.value == "system_status"

    def test_notification_priority_enum(self):
        """Test NotificationPriority enum values."""
        assert NotificationPriority.LOW.value == 1
        assert NotificationPriority.NORMAL.value == 2
        assert NotificationPriority.HIGH.value == 3
        assert NotificationPriority.CRITICAL.value == 4
