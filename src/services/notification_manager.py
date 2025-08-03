"""
Notification Manager for Telegram Bot integration.

This module provides comprehensive notification functionality including
Telegram Bot API integration, message formatting, and notification queuing.
"""

import logging
import threading
import time
from datetime import datetime
from enum import Enum
from queue import Empty, Queue
from typing import Any, Dict, Optional

import requests

from ..config import TradingConfig
from ..models.data_models import CompletedTrade, TradingSignal

logger = logging.getLogger(__name__)


class NotificationType(Enum):
    """Enumeration for different notification types."""

    SIGNAL = "signal"
    TRADE_RESULT = "trade_result"
    ERROR = "error"
    WARNING = "warning"
    DAILY_SUMMARY = "daily_summary"
    SYSTEM_STATUS = "system_status"


class NotificationPriority(Enum):
    """Enumeration for notification priorities."""

    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


class NotificationMessage:
    """Represents a notification message to be sent."""

    def __init__(
        self,
        message_type: NotificationType,
        content: str,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        data: Optional[Dict[str, Any]] = None,
        timestamp: Optional[datetime] = None,
    ):
        self.message_type = message_type
        self.content = content
        self.priority = priority
        self.data = data or {}
        self.timestamp = timestamp or datetime.now()
        self.retry_count = 0
        self.max_retries = 3


class NotificationManager:
    """
    Notification manager with Telegram Bot API integration.

    This class provides:
    - Telegram Bot API integration for sending messages
    - Message formatting for different notification types
    - Notification queuing and retry logic for failed sends
    - Rate limiting to respect Telegram API limits
    - Asynchronous message processing
    """

    def __init__(self, config: TradingConfig):
        """
        Initialize the notification manager.

        Args:
            config: Trading configuration containing Telegram bot credentials
        """
        self.config = config
        self.bot_token = config.telegram_bot_token
        self.chat_id = config.telegram_chat_id

        # API configuration
        self.api_base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self.timeout = 30

        # Rate limiting (Telegram allows 30 messages per second)
        self.rate_limit_delay = 0.1  # 100ms between messages
        self.last_send_time = 0

        # Retry configuration
        self.max_retries = 3
        self.base_delay = 1.0
        self.max_delay = 60.0

        # Message queue for failed sends
        self.message_queue = Queue()
        self.queue_processor_running = False
        self.queue_thread = None

        # Validate configuration
        self._validate_config()

        # Start queue processor
        self._start_queue_processor()

    def _validate_config(self) -> None:
        """
        Validate Telegram configuration.

        Raises:
            ValueError: If configuration is invalid
        """
        if not self.bot_token:
            raise ValueError("Telegram bot token not configured")

        if not self.chat_id:
            raise ValueError("Telegram chat ID not configured")

        # Validate bot token format
        if not self.bot_token.count(":") == 1:
            raise ValueError("Invalid Telegram bot token format")

        # Validate chat ID format (should be numeric or start with -)
        try:
            int(self.chat_id)
        except ValueError:
            raise ValueError("Invalid Telegram chat ID format")

    def _start_queue_processor(self) -> None:
        """Start the background queue processor thread."""
        if not self.queue_processor_running:
            self.queue_processor_running = True
            self.queue_thread = threading.Thread(
                target=self._process_message_queue, daemon=True
            )
            self.queue_thread.start()
            logger.info("Notification queue processor started")

    def _stop_queue_processor(self) -> None:
        """Stop the background queue processor thread."""
        self.queue_processor_running = False
        if self.queue_thread and self.queue_thread.is_alive():
            self.queue_thread.join(timeout=5)
        logger.info("Notification queue processor stopped")

    def _process_message_queue(self) -> None:
        """Process queued messages in background thread."""
        while self.queue_processor_running:
            try:
                # Get message from queue with timeout
                message = self.message_queue.get(timeout=1)

                # Try to send the message
                success = self._send_telegram_message(message.content)

                if not success:
                    message.retry_count += 1
                    if message.retry_count < message.max_retries:
                        # Re-queue for retry
                        self.message_queue.put(message)
                        logger.warning(
                            f"Message failed, retry {message.retry_count}/{message.max_retries}"
                        )
                    else:
                        logger.error(
                            f"Message failed after {message.max_retries} retries: "
                            f"{message.content[:100]}..."
                        )

                self.message_queue.task_done()

            except Empty:
                # No messages in queue, continue
                continue
            except Exception as e:
                logger.error(f"Error processing message queue: {e}")

    def _respect_rate_limit(self) -> None:
        """Ensure we don't exceed Telegram API rate limits."""
        current_time = time.time()
        time_since_last = current_time - self.last_send_time

        if time_since_last < self.rate_limit_delay:
            sleep_time = self.rate_limit_delay - time_since_last
            time.sleep(sleep_time)

        self.last_send_time = time.time()

    def _send_telegram_message(
        self, message: str, parse_mode: str = "Markdown"
    ) -> bool:
        """
        Send a message via Telegram Bot API.

        Args:
            message: Message text to send
            parse_mode: Message parsing mode (Markdown or HTML)

        Returns:
            True if message was sent successfully, False otherwise
        """
        try:
            # Respect rate limits
            self._respect_rate_limit()

            # Prepare request data
            data = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            }

            # Send request
            response = requests.post(
                f"{self.api_base_url}/sendMessage", json=data, timeout=self.timeout
            )

            if response.status_code == 200:
                logger.debug("Telegram message sent successfully")
                return True
            else:
                logger.error(
                    f"Telegram API error: {response.status_code} - {response.text}"
                )
                return False

        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending Telegram message: {e}")
            return False

    def _format_signal_notification(self, signal: TradingSignal) -> str:
        """
        Format a trade signal notification message.

        Args:
            signal: Trading signal to format

        Returns:
            Formatted message string
        """
        direction_emoji = "🟢" if signal.direction == "BUY" else "🔴"
        confidence_stars = "⭐" * int(signal.confidence * 5)

        message = f"""
{direction_emoji} *TRADE SIGNAL* {direction_emoji}

📊 *Symbol:* {signal.symbol}
📈 *Direction:* {signal.direction}
💰 *Entry Price:* ${signal.entry_price:,.2f}
🛑 *Stop Loss:* ${signal.stop_loss:,.2f}
🎯 *Take Profit:* ${signal.take_profit[0]:,.2f}"""

        if len(signal.take_profit) > 1:
            message += f" / ${signal.take_profit[1]:,.2f}"

        message += f"""
📏 *Position Size:* {signal.position_size:.4f}
{confidence_stars} *Confidence:* {signal.confidence:.1%}

💡 *Reason:* {signal.reason}

🕐 *Time:* {signal.timestamp.strftime("%Y-%m-%d %H:%M:%S")}
"""

        if signal.timeframe_analysis:
            message += "\n📋 *Analysis:*\n"
            for timeframe, analysis in signal.timeframe_analysis.items():
                message += f"• {timeframe}: {analysis}\n"

        return message.strip()

    def _format_trade_result_notification(
        self, trade: CompletedTrade, trade_id: Optional[str] = None
    ) -> str:
        """
        Format a trade result notification message.

        Args:
            trade: Completed trade to format
            trade_id: Optional trade identifier

        Returns:
            Formatted message string
        """
        profit_emoji = "💚" if trade.pnl_usdt > 0 else "❌"
        direction_emoji = "🟢" if trade.direction == "BUY" else "🔴"

        message = f"""
{profit_emoji} *TRADE CLOSED* {profit_emoji}

📊 *Symbol:* {trade.symbol}
📈 *Direction:* {trade.direction}
💰 *Entry:* ${trade.entry_price:,.2f}
💰 *Exit:* ${trade.exit_price:,.2f}
📏 *Size:* {trade.position_size:.4f}

💵 *P&L:* ${trade.pnl_usdt:+,.2f} ({trade.pnl_percentage:+.2f}%)
⏱️ *Duration:* {str(trade.duration).split(".")[0]}
🏁 *Exit Reason:* {trade.exit_reason}

🕐 *Entry Time:* {trade.entry_time.strftime("%Y-%m-%d %H:%M:%S")}
🕐 *Exit Time:* {trade.exit_time.strftime("%Y-%m-%d %H:%M:%S")}
"""

        if trade_id:
            message += f"\n🆔 *Trade ID:* {trade_id}"

        return message.strip()

    def _format_error_notification(
        self,
        error_message: str,
        error_type: str = "ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Format an error notification message.

        Args:
            error_message: Error message
            error_type: Type of error (ERROR, WARNING, etc.)
            details: Optional additional error details

        Returns:
            Formatted message string
        """
        emoji = "🚨" if error_type == "ERROR" else "⚠️"

        message = f"""
{emoji} *{error_type}* {emoji}

❗ *Message:* {error_message}

🕐 *Time:* {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
"""

        if details:
            message += "\n📋 *Details:*\n"
            for key, value in details.items():
                message += f"• {key}: {value}\n"

        return message.strip()

    def _format_daily_summary_notification(self, summary_data: Dict[str, Any]) -> str:
        """
        Format a daily summary notification message.

        Args:
            summary_data: Dictionary containing daily summary data

        Returns:
            Formatted message string
        """
        total_pnl = summary_data.get("total_pnl_usdt", 0.0)
        profit_emoji = "💚" if total_pnl > 0 else "❌" if total_pnl < 0 else "➖"

        message = f"""
📊 *DAILY SUMMARY* 📊

📅 *Date:* {summary_data.get("date", "N/A")}

📈 *Signals Generated:* {summary_data.get("total_signals", 0)}
⚡ *Trades Executed:* {summary_data.get("trades_executed", 0)}
✅ *Winning Trades:* {summary_data.get("winning_trades", 0)}
❌ *Losing Trades:* {summary_data.get("losing_trades", 0)}

{profit_emoji} *Total P&L:* ${total_pnl:+,.2f}
🎯 *Win Rate:* {summary_data.get("win_rate", 0):.1f}%

🏆 *Largest Win:* ${summary_data.get("largest_win", 0):,.2f}
💔 *Largest Loss:* ${summary_data.get("largest_loss", 0):,.2f}
📉 *Max Drawdown:* {summary_data.get("max_drawdown", 0):.1%}
"""

        notes = summary_data.get("notes")
        if notes:
            message += f"\n📝 *Notes:* {notes}"

        return message.strip()

    def _format_system_status_notification(
        self, status: str, details: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Format a system status notification message.

        Args:
            status: System status message
            details: Optional additional status details

        Returns:
            Formatted message string
        """
        emoji = (
            "🟢" if "started" in status.lower() or "online" in status.lower() else "🔴"
        )

        message = f"""
{emoji} *SYSTEM STATUS* {emoji}

📊 *Status:* {status}

🕐 *Time:* {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
"""

        if details:
            message += "\n📋 *Details:*\n"
            for key, value in details.items():
                message += f"• {key}: {value}\n"

        return message.strip()

    def send_signal_notification(self, signal: TradingSignal) -> bool:
        """
        Send a trade signal notification.

        Args:
            signal: Trading signal to notify about

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            message = self._format_signal_notification(signal)
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.SIGNAL,
                    message,
                    NotificationPriority.HIGH,
                    {"signal": signal},
                )
                self.message_queue.put(notification)
                logger.warning("Signal notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send signal notification: {e}")
            return False

    def send_trade_result_notification(
        self, trade: CompletedTrade, trade_id: Optional[str] = None
    ) -> bool:
        """
        Send a trade result notification.

        Args:
            trade: Completed trade to notify about
            trade_id: Optional trade identifier

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            message = self._format_trade_result_notification(trade, trade_id)
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.TRADE_RESULT,
                    message,
                    NotificationPriority.HIGH,
                    {"trade": trade, "trade_id": trade_id},
                )
                self.message_queue.put(notification)
                logger.warning("Trade result notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send trade result notification: {e}")
            return False

    def send_error_notification(
        self,
        error_message: str,
        error_type: str = "ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Send an error notification.

        Args:
            error_message: Error message
            error_type: Type of error (ERROR, WARNING, etc.)
            details: Optional additional error details

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            message = self._format_error_notification(
                error_message, error_type, details
            )
            priority = (
                NotificationPriority.CRITICAL
                if error_type == "ERROR"
                else NotificationPriority.NORMAL
            )
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.ERROR
                    if error_type == "ERROR"
                    else NotificationType.WARNING,
                    message,
                    priority,
                    {
                        "error_message": error_message,
                        "error_type": error_type,
                        "details": details,
                    },
                )
                self.message_queue.put(notification)
                logger.warning("Error notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send error notification: {e}")
            return False

    def send_daily_summary_notification(self, summary_data: Dict[str, Any]) -> bool:
        """
        Send a daily summary notification.

        Args:
            summary_data: Dictionary containing daily summary data

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            message = self._format_daily_summary_notification(summary_data)
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.DAILY_SUMMARY,
                    message,
                    NotificationPriority.NORMAL,
                    {"summary_data": summary_data},
                )
                self.message_queue.put(notification)
                logger.warning("Daily summary notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send daily summary notification: {e}")
            return False

    def send_system_status_notification(
        self, status: str, details: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Send a system status notification.

        Args:
            status: System status message
            details: Optional additional status details

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            message = self._format_system_status_notification(status, details)
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.SYSTEM_STATUS,
                    message,
                    NotificationPriority.NORMAL,
                    {"status": status, "details": details},
                )
                self.message_queue.put(notification)
                logger.warning("System status notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send system status notification: {e}")
            return False

    def send_custom_notification(
        self, message: str, priority: NotificationPriority = NotificationPriority.NORMAL
    ) -> bool:
        """
        Send a custom notification message.

        Args:
            message: Custom message to send
            priority: Message priority

        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            success = self._send_telegram_message(message)

            if not success:
                # Queue for retry
                notification = NotificationMessage(
                    NotificationType.SYSTEM_STATUS,
                    message,
                    priority,
                    {"custom_message": message},
                )
                self.message_queue.put(notification)
                logger.warning("Custom notification queued for retry")

            return success

        except Exception as e:
            logger.error(f"Failed to send custom notification: {e}")
            return False

    def test_connection(self) -> bool:
        """
        Test the connection to Telegram Bot API.

        Returns:
            True if connection is successful, False otherwise
        """
        try:
            # Test with getMe API call
            response = requests.get(f"{self.api_base_url}/getMe", timeout=self.timeout)

            if response.status_code == 200:
                bot_info = response.json()
                if bot_info.get("ok"):
                    logger.info(
                        f"Telegram bot connection successful: {bot_info['result']['username']}"
                    )
                    return True

            logger.error(f"Telegram bot connection failed: {response.text}")
            return False

        except Exception as e:
            logger.error(f"Telegram bot connection test failed: {e}")
            return False

    def get_queue_status(self) -> Dict[str, Any]:
        """
        Get the current status of the message queue.

        Returns:
            Dictionary containing queue status information
        """
        return {
            "queue_size": self.message_queue.qsize(),
            "processor_running": self.queue_processor_running,
            "thread_alive": self.queue_thread.is_alive()
            if self.queue_thread
            else False,
            "last_send_time": datetime.fromtimestamp(self.last_send_time)
            if self.last_send_time
            else None,
        }

    def clear_queue(self) -> int:
        """
        Clear all messages from the queue.

        Returns:
            Number of messages that were cleared
        """
        count = 0
        try:
            while True:
                self.message_queue.get_nowait()
                count += 1
        except Empty:
            pass

        logger.info(f"Cleared {count} messages from notification queue")
        return count

    def close(self) -> None:
        """Clean up resources and stop background threads."""
        logger.info("Shutting down notification manager...")

        # Stop queue processor
        self._stop_queue_processor()

        # Clear any remaining messages
        remaining = self.clear_queue()
        if remaining > 0:
            logger.warning(
                f"Discarded {remaining} unsent notifications during shutdown"
            )

        logger.info("Notification manager shutdown complete")
