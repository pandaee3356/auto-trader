"""
Demo script showing how to use the TradeLogger for Google Sheets integration.

This script demonstrates the complete workflow of logging trading activities
to Google Sheets including signals, trades, and performance metrics.
"""

import os
import sys
from datetime import datetime, timedelta

# Add the src directory to the path so we can import our modules
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))

from config import TradingConfig
from models.data_models import CompletedTrade, TradingSignal
from services.trade_logger import TradeLogger


def demo_trade_logger():
    """Demonstrate TradeLogger functionality."""
    print("=== TradeLogger Demo ===\n")

    # Check if credentials file exists
    credentials_path = "credentials.json"
    if not os.path.exists(credentials_path):
        print(f"❌ Google Sheets credentials file not found: {credentials_path}")
        print("Please create a service account and download the credentials file.")
        print(
            "See: https://docs.gspread.org/en/latest/oauth2.html#for-bots-using-service-account"
        )
        return False

    try:
        # 1. Initialize TradeLogger
        print("1. Initializing TradeLogger...")
        config = TradingConfig(google_sheets_credentials=credentials_path)
        logger = TradeLogger(config)

        # 2. Initialize spreadsheet
        print("2. Setting up Google Sheets...")
        logger.initialize_spreadsheet("Trading System Demo Log")

        # 3. Test connection
        print("3. Testing connection...")
        if logger.test_connection():
            print("✅ Successfully connected to Google Sheets API")
        else:
            print("❌ Failed to connect to Google Sheets API")
            return False

        # 4. Log a trade signal
        print("\n4. Logging trade signal...")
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

        if logger.log_trade_signal(signal):
            print("✅ Trade signal logged successfully")
        else:
            print("❌ Failed to log trade signal")

        # 5. Simulate trade execution and log result
        print("\n5. Logging trade result...")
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

        if logger.log_trade_result(trade, "DEMO_TRADE_001"):
            print("✅ Trade result logged successfully")
        else:
            print("❌ Failed to log trade result")

        # 6. Update signal status
        print("\n6. Updating signal status...")
        if logger.update_signal_status(signal.timestamp, signal.symbol, "Executed"):
            print("✅ Signal status updated successfully")
        else:
            print("❌ Failed to update signal status")

        # 7. Log daily summary
        print("\n7. Logging daily summary...")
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

        if logger.log_daily_summary(daily_summary):
            print("✅ Daily summary logged successfully")
        else:
            print("❌ Failed to log daily summary")

        # 8. Log performance metrics
        print("\n8. Logging performance metrics...")
        performance_metrics = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total_trades": 10,
            "win_rate": 80.0,
            "profit_factor": 3.2,
            "average_win": 175.0,
            "average_loss": -55.0,
            "max_drawdown": 0.05,
            "sharpe_ratio": 2.4,
            "total_return": 0.12,
            "account_balance": 11200.0,
        }

        if logger.log_performance_metrics(performance_metrics):
            print("✅ Performance metrics logged successfully")
        else:
            print("❌ Failed to log performance metrics")

        # 9. Retrieve and display statistics
        print("\n9. Retrieving trade statistics...")
        stats = logger.get_trade_statistics(30)
        print("📊 Trade Statistics (Last 30 days):")
        print(f"   Total Trades: {stats['total_trades']}")
        print(f"   Winning Trades: {stats['winning_trades']}")
        print(f"   Losing Trades: {stats['losing_trades']}")
        print(f"   Win Rate: {stats['win_rate']:.2f}%")
        print(f"   Total P&L: ${stats['total_pnl']:.2f}")

        # 10. Get recent signals
        print("\n10. Retrieving recent signals...")
        recent_signals = logger.get_recent_signals(3)
        print(f"📈 Recent Signals ({len(recent_signals)} found):")
        for i, signal_data in enumerate(recent_signals[-3:], 1):
            print(
                f"   {i}. {signal_data.get('Symbol', 'N/A')} "
                f"{signal_data.get('Direction', 'N/A')} at "
                f"{signal_data.get('Entry Price', 'N/A')} "
                f"({signal_data.get('Status', 'N/A')})"
            )

        # 11. Clean up
        print("\n11. Cleaning up...")
        logger.close()
        print("✅ TradeLogger closed successfully")

        print("\n🎉 Demo completed successfully!")
        print("📋 Check your Google Sheets: 'Trading System Demo Log'")

        return True

    except Exception as e:
        print(f"❌ Demo failed with error: {e}")
        return False


def main():
    """Main function to run the demo."""
    print("TradeLogger Demo - Google Sheets Integration")
    print("=" * 50)

    success = demo_trade_logger()

    if success:
        print("\n✅ Demo completed successfully!")
        print("Your trading data has been logged to Google Sheets.")
    else:
        print("\n❌ Demo failed. Please check the error messages above.")

    return 0 if success else 1


if __name__ == "__main__":
    exit(main())
