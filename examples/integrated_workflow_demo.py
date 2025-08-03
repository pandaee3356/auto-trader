"""
Integrated workflow demo showing how all services work together.

This script demonstrates how the NotificationManager, TradeLogger, and RiskManager
work together in a complete trading workflow.
"""

import os
import sys
from datetime import datetime, timedelta

# Add the src directory to the path so we can import our modules
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))

from config import TradingConfig
from models.data_models import CompletedTrade, TradingSignal
from services.notification_manager import NotificationManager
from services.risk_manager import RiskManager


def demo_integrated_workflow():
    """Demonstrate integrated workflow with multiple services."""
    print("=== Integrated Workflow Demo ===\n")

    # Check if Telegram credentials are available
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        print("⚠️  Telegram credentials not found - notifications will be skipped")
        print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to enable notifications")
        use_telegram = False
    else:
        use_telegram = True

    try:
        # 1. Initialize services
        print("1. Initializing services...")
        config = TradingConfig(
            telegram_bot_token=bot_token or "dummy", telegram_chat_id=chat_id or "dummy"
        )

        risk_manager = RiskManager(config)

        if use_telegram:
            notification_manager = NotificationManager(config)
            if notification_manager.test_connection():
                print("✅ NotificationManager initialized and connected")
            else:
                print("❌ NotificationManager connection failed")
                use_telegram = False

        print("✅ RiskManager initialized")

        # 2. Simulate receiving a trading signal
        print("\n2. Processing trading signal...")
        signal = TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=48000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.85,
            timestamp=datetime.now(),
            reason="Integrated demo - SMA divergence bullish signal",
            timeframe_analysis={
                "4h": "bullish_trend",
                "1h": "pullback_confirmed",
                "15m": "entry_signal_detected",
            },
        )

        print(
            f"📊 Signal received: {signal.symbol} {signal.direction} at ${signal.entry_price:,.2f}"
        )

        # 3. Validate signal with risk manager
        print("\n3. Validating signal with risk manager...")
        account_balance = 10000.0
        validation = risk_manager.validate_trade_signal(signal, account_balance)

        if validation["valid"]:
            print("✅ Signal validation passed")

            # Send signal notification
            if use_telegram:
                notification_success = notification_manager.send_signal_notification(
                    signal
                )
                if notification_success:
                    print("✅ Signal notification sent to Telegram")
                else:
                    print("❌ Failed to send signal notification")
        else:
            print("❌ Signal validation failed:")
            for reason in validation["reasons"]:
                print(f"   • {reason}")

            # Send error notification
            if use_telegram:
                notification_manager.send_error_notification(
                    f"Signal validation failed for {signal.symbol}",
                    "WARNING",
                    {"reasons": validation["reasons"]},
                )
                print("⚠️  Error notification sent to Telegram")

            return False

        # 4. Calculate optimal position size
        print("\n4. Calculating optimal position size...")
        stop_distance = abs(signal.entry_price - signal.stop_loss)
        optimal_size = risk_manager.calculate_position_size(
            account_balance, None, stop_distance, signal.entry_price
        )

        print(f"📏 Recommended position size: {optimal_size:.6f} BTC")
        print(f"📏 Original signal size: {signal.position_size:.6f} BTC")

        if abs(optimal_size - signal.position_size) > 0.001:
            print("⚠️  Position size adjusted for risk management")
            signal.position_size = optimal_size

        # 5. Simulate trade execution and completion
        print("\n5. Simulating trade execution...")
        entry_time = signal.timestamp
        exit_time = entry_time + timedelta(hours=2, minutes=30)

        # Simulate hitting first take profit
        trade = CompletedTrade(
            symbol=signal.symbol,
            direction=signal.direction,
            entry_price=signal.entry_price,
            exit_price=signal.take_profit[0],  # Hit first TP
            position_size=signal.position_size,
            pnl_usdt=(signal.take_profit[0] - signal.entry_price)
            * signal.position_size,
            pnl_percentage=(
                (signal.take_profit[0] - signal.entry_price) / signal.entry_price
            )
            * 100,
            duration=exit_time - entry_time,
            exit_reason="Take profit 1 hit",
            entry_time=entry_time,
            exit_time=exit_time,
        )

        print(
            f"✅ Trade completed: ${trade.pnl_usdt:+,.2f} ({trade.pnl_percentage:+.2f}%)"
        )

        # 6. Update risk manager with trade result
        print("\n6. Updating risk management metrics...")
        risk_manager.update_daily_pnl(trade.pnl_usdt)

        # Get updated risk metrics
        risk_metrics = risk_manager.get_risk_metrics()
        print(f"📊 Daily P&L: ${risk_metrics['daily_pnl']:+,.2f}")
        print(f"📊 Daily trades: {risk_metrics['daily_trades']}")
        print(f"📊 Current drawdown: {risk_metrics['current_drawdown']:.2%}")

        # 7. Send trade result notification
        if use_telegram:
            print("\n7. Sending trade result notification...")
            trade_notification_success = (
                notification_manager.send_trade_result_notification(
                    trade, "DEMO_INTEGRATED_001"
                )
            )

            if trade_notification_success:
                print("✅ Trade result notification sent to Telegram")
            else:
                print("❌ Failed to send trade result notification")

        # 8. Generate and send daily summary
        print("\n8. Generating daily summary...")
        daily_summary = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_signals": 1,
            "trades_executed": 1,
            "winning_trades": 1 if trade.pnl_usdt > 0 else 0,
            "losing_trades": 0 if trade.pnl_usdt > 0 else 1,
            "total_pnl_usdt": trade.pnl_usdt,
            "win_rate": 100.0 if trade.pnl_usdt > 0 else 0.0,
            "largest_win": trade.pnl_usdt if trade.pnl_usdt > 0 else 0.0,
            "largest_loss": trade.pnl_usdt if trade.pnl_usdt < 0 else 0.0,
            "max_drawdown": risk_metrics["current_drawdown"],
            "notes": "Integrated workflow demo - successful trade execution",
        }

        print("📈 Daily Summary:")
        print(f"   • Signals: {daily_summary['total_signals']}")
        print(f"   • Trades: {daily_summary['trades_executed']}")
        print(f"   • Win Rate: {daily_summary['win_rate']:.1f}%")
        print(f"   • Total P&L: ${daily_summary['total_pnl_usdt']:+,.2f}")

        if use_telegram:
            summary_notification_success = (
                notification_manager.send_daily_summary_notification(daily_summary)
            )

            if summary_notification_success:
                print("✅ Daily summary notification sent to Telegram")
            else:
                print("❌ Failed to send daily summary notification")

        # 9. Demonstrate error handling
        print("\n9. Demonstrating error handling...")

        # Simulate a system error
        if use_telegram:
            error_notification_success = notification_manager.send_error_notification(
                "Demo system error - This is a simulated error for testing",
                "ERROR",
                {
                    "component": "IntegratedWorkflow",
                    "error_type": "simulation",
                    "timestamp": datetime.now().isoformat(),
                    "severity": "low",
                },
            )

            if error_notification_success:
                print("✅ Error notification sent to Telegram")
            else:
                print("❌ Failed to send error notification")

        # 10. Clean up
        print("\n10. Cleaning up...")
        if use_telegram:
            # Send final status notification
            notification_manager.send_system_status_notification(
                "Integrated workflow demo completed successfully",
                {
                    "total_notifications": 4,
                    "trade_pnl": f"${trade.pnl_usdt:+,.2f}",
                    "demo_status": "success",
                },
            )
            notification_manager.close()
            print("✅ NotificationManager closed")

        print("✅ RiskManager metrics updated")

        print("\n🎉 Integrated workflow demo completed successfully!")

        if use_telegram:
            print("📱 Check your Telegram chat for all notifications!")
        else:
            print("💡 Set up Telegram credentials to see notifications in action!")

        return True

    except Exception as e:
        print(f"❌ Demo failed with error: {e}")
        if use_telegram and "notification_manager" in locals():
            notification_manager.send_error_notification(
                f"Integrated workflow demo failed: {str(e)}", "ERROR"
            )
        return False


def main():
    """Main function to run the demo."""
    print("Integrated Workflow Demo")
    print("Trading System Services Integration")
    print("=" * 50)

    success = demo_integrated_workflow()

    if success:
        print("\n✅ Integrated workflow demo completed successfully!")
        print(
            "This demonstrates how all services work together in a real trading scenario."
        )
    else:
        print("\n❌ Demo failed. Please check the error messages above.")

    return 0 if success else 1


if __name__ == "__main__":
    exit(main())
