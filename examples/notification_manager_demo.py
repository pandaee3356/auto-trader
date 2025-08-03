"""
Demo script showing how to use the NotificationManager for Telegram notifications.

This script demonstrates the complete workflow of sending various types of
notifications via Telegram including signals, trades, errors, and summaries.
"""

import os
import sys
from datetime import datetime, timedelta

# Add the src directory to the path so we can import our modules
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))

from config import TradingConfig
from models.data_models import CompletedTrade, TradingSignal
from services.notification_manager import NotificationManager, NotificationPriority


def demo_notification_manager():
    """Demonstrate NotificationManager functionality."""
    print("=== NotificationManager Demo ===\n")

    # Check if credentials are available
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        print("❌ Telegram bot credentials not found in environment variables")
        print("Please set the following environment variables:")
        print("  TELEGRAM_BOT_TOKEN=your_bot_token")
        print("  TELEGRAM_CHAT_ID=your_chat_id")
        print("\nTo get these:")
        print("1. Create a bot with @BotFather on Telegram")
        print("2. Get your chat ID by messaging @userinfobot")
        return False

    try:
        # 1. Initialize NotificationManager
        print("1. Initializing NotificationManager...")
        config = TradingConfig(telegram_bot_token=bot_token, telegram_chat_id=chat_id)
        manager = NotificationManager(config)

        # 2. Test connection
        print("2. Testing connection...")
        if manager.test_connection():
            print("✅ Successfully connected to Telegram Bot API")
        else:
            print("❌ Failed to connect to Telegram Bot API")
            return False

        # 3. Send system startup notification
        print("\n3. Sending system startup notification...")
        startup_success = manager.send_system_status_notification(
            "Trading System Demo Started",
            {
                "version": "1.0.0",
                "mode": "demo",
                "timestamp": datetime.now().isoformat(),
            },
        )

        if startup_success:
            print("✅ System startup notification sent")
        else:
            print("❌ Failed to send system startup notification")

        # 4. Send a trade signal notification
        print("\n4. Sending trade signal notification...")
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=48000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.85,
            timestamp=datetime.now(),
            reason="Demo signal - SMA divergence bullish pattern detected",
            timeframe_analysis={
                "4h": "bullish_trend",
                "1h": "pullback_confirmed",
                "15m": "entry_signal",
            },
        )

        signal_success = manager.send_signal_notification(signal)

        if signal_success:
            print("✅ Trade signal notification sent")
        else:
            print("❌ Failed to send trade signal notification")

        # 5. Send a trade result notification
        print("\n5. Sending trade result notification...")
        entry_time = signal.timestamp
        exit_time = entry_time + timedelta(hours=2, minutes=15)

        trade = CompletedTrade(
            symbol=signal.symbol,
            direction=signal.direction,
            entry_price=signal.entry_price,
            exit_price=52000.0,  # Hit first take profit
            position_size=signal.position_size,
            pnl_usdt=200.0,  # (52000 - 50000) * 0.1 = 200
            pnl_percentage=4.0,
            duration=exit_time - entry_time,
            exit_reason="Take profit 1 hit",
            entry_time=entry_time,
            exit_time=exit_time,
        )

        trade_success = manager.send_trade_result_notification(trade, "DEMO_TRADE_001")

        if trade_success:
            print("✅ Trade result notification sent")
        else:
            print("❌ Failed to send trade result notification")

        # 6. Send an error notification
        print("\n6. Sending error notification...")
        error_success = manager.send_error_notification(
            "Demo error - This is a test error message",
            "WARNING",
            {
                "component": "NotificationManager",
                "error_code": "DEMO_001",
                "severity": "low",
            },
        )

        if error_success:
            print("✅ Error notification sent")
        else:
            print("❌ Failed to send error notification")

        # 7. Send daily summary notification
        print("\n7. Sending daily summary notification...")
        daily_summary = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_signals": 3,
            "trades_executed": 2,
            "winning_trades": 2,
            "losing_trades": 0,
            "total_pnl_usdt": 350.0,
            "win_rate": 100.0,
            "largest_win": 200.0,
            "largest_loss": 0.0,
            "max_drawdown": 0.0,
            "notes": "Demo day - excellent performance",
        }

        summary_success = manager.send_daily_summary_notification(daily_summary)

        if summary_success:
            print("✅ Daily summary notification sent")
        else:
            print("❌ Failed to send daily summary notification")

        # 8. Send custom notification
        print("\n8. Sending custom notification...")
        custom_message = """
🎯 *Custom Demo Notification*

This is a custom formatted message demonstrating:

• *Bold text formatting*
• _Italic text formatting_
• `Code formatting`

📊 *Demo Statistics:*
• Messages sent: 6
• Success rate: 100%
• Demo status: ✅ Complete

🕐 *Time:* """ + datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        custom_success = manager.send_custom_notification(
            custom_message.strip(), NotificationPriority.NORMAL
        )

        if custom_success:
            print("✅ Custom notification sent")
        else:
            print("❌ Failed to send custom notification")

        # 9. Check queue status
        print("\n9. Checking queue status...")
        queue_status = manager.get_queue_status()
        print("📊 Queue Status:")
        print(f"   Queue Size: {queue_status['queue_size']}")
        print(f"   Processor Running: {queue_status['processor_running']}")
        print(f"   Thread Alive: {queue_status['thread_alive']}")
        if queue_status["last_send_time"]:
            print(f"   Last Send Time: {queue_status['last_send_time']}")

        # 10. Send final system shutdown notification
        print("\n10. Sending system shutdown notification...")
        shutdown_success = manager.send_system_status_notification(
            "Trading System Demo Completed",
            {
                "total_notifications": 7,
                "demo_duration": "< 1 minute",
                "status": "success",
            },
        )

        if shutdown_success:
            print("✅ System shutdown notification sent")
        else:
            print("❌ Failed to send system shutdown notification")

        # 11. Clean up
        print("\n11. Cleaning up...")
        manager.close()
        print("✅ NotificationManager closed successfully")

        print("\n🎉 Demo completed successfully!")
        print("📱 Check your Telegram chat for all the notifications!")

        return True

    except Exception as e:
        print(f"❌ Demo failed with error: {e}")
        return False


def main():
    """Main function to run the demo."""
    print("NotificationManager Demo - Telegram Integration")
    print("=" * 50)

    success = demo_notification_manager()

    if success:
        print("\n✅ Demo completed successfully!")
        print("All notifications have been sent to your Telegram chat.")
    else:
        print("\n❌ Demo failed. Please check the error messages above.")

    return 0 if success else 1


if __name__ == "__main__":
    exit(main())
