# Telegram Integration Guide

This guide explains how to set up and use the Telegram integration for notifications in the SMA Divergence Trading System.

## Overview

The NotificationManager class provides comprehensive integration with Telegram Bot API to send:
- Trade signal notifications with detailed analysis
- Trade result notifications with P&L calculations
- Error and warning alerts
- Daily trading summaries
- System status updates
- Custom formatted messages

## Prerequisites

1. **Telegram Account**: You need a Telegram account
2. **Telegram Bot**: Create a bot using @BotFather
3. **Chat ID**: Get your chat ID to receive messages
4. **Internet Connection**: Required for API communication

## Setup Instructions

### 1. Create a Telegram Bot

1. Open Telegram and search for `@BotFather`
2. Start a conversation with BotFather
3. Send `/newbot` command
4. Follow the prompts to:
   - Choose a name for your bot (e.g., "My Trading Bot")
   - Choose a username for your bot (must end with "bot", e.g., "my_trading_bot")
5. BotFather will provide you with a bot token like: `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`
6. **Save this token securely** - you'll need it for configuration

### 2. Get Your Chat ID

#### Method 1: Using @userinfobot
1. Search for `@userinfobot` in Telegram
2. Start a conversation and send any message
3. The bot will reply with your user information including your Chat ID

#### Method 2: Using your bot
1. Start a conversation with your newly created bot
2. Send any message to your bot
3. Open this URL in your browser (replace `YOUR_BOT_TOKEN`):
   ```
   https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates
   ```
4. Look for the `"chat":{"id":` field in the response

#### Method 3: For group chats
1. Add your bot to the group
2. Send a message mentioning the bot (e.g., "@your_bot_name hello")
3. Use the getUpdates URL method above
4. The chat ID for groups will be negative (e.g., `-123456789`)

### 3. Configure the Application

Update your `config.yaml` or `config.json` file:

```yaml
# Telegram Integration
telegram_bot_token: "123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
telegram_chat_id: "123456789"
```

Or set environment variables:
```bash
export TRADING_TELEGRAM_BOT_TOKEN="123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
export TRADING_TELEGRAM_CHAT_ID="123456789"
```

## Usage

### Basic Usage

```python
from src.config import TradingConfig
from src.services.notification_manager import NotificationManager

# Initialize
config = TradingConfig()
manager = NotificationManager(config)

# Test connection
if manager.test_connection():
    print("Connected successfully!")

# Send a simple message
manager.send_custom_notification("Hello from trading system!")
```

### Trade Signal Notifications

```python
from src.models.data_models import TradingSignal
from datetime import datetime

signal = TradingSignal(
    symbol="BTCUSDT",
    direction="BUY",
    entry_price=50000.0,
    stop_loss=48000.0,
    take_profit=[52000.0, 54000.0],
    position_size=0.1,
    confidence=0.85,
    timestamp=datetime.now(),
    reason="SMA divergence bullish signal",
    timeframe_analysis={"4h": "bullish", "1h": "pullback"}
)

manager.send_signal_notification(signal)
```

### Trade Result Notifications

```python
from src.models.data_models import CompletedTrade
from datetime import datetime, timedelta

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
    entry_time=datetime.now() - timedelta(hours=2),
    exit_time=datetime.now()
)

manager.send_trade_result_notification(trade, "TRADE_001")
```

### Error Notifications

```python
# Send error notification
manager.send_error_notification(
    "Connection to Binance API failed",
    "ERROR",
    {"component": "DataManager", "retry_count": 3}
)

# Send warning notification
manager.send_error_notification(
    "High latency detected",
    "WARNING",
    {"latency_ms": 2500, "threshold_ms": 2000}
)
```

### Daily Summary Notifications

```python
daily_summary = {
    "date": "2024-01-01",
    "total_signals": 5,
    "trades_executed": 3,
    "winning_trades": 2,
    "losing_trades": 1,
    "total_pnl_usdt": 150.0,
    "win_rate": 66.67,
    "largest_win": 200.0,
    "largest_loss": -50.0,
    "max_drawdown": 0.05,
    "notes": "Good trading day"
}

manager.send_daily_summary_notification(daily_summary)
```

### System Status Notifications

```python
# System startup
manager.send_system_status_notification(
    "Trading system started successfully",
    {"version": "1.0.0", "mode": "live"}
)

# System shutdown
manager.send_system_status_notification(
    "Trading system shutting down",
    {"uptime": "8 hours", "trades_today": 5}
)
```

## Message Formatting

The NotificationManager uses Telegram's Markdown formatting:

### Supported Formatting
- **Bold text**: `*bold*`
- *Italic text*: `_italic_`
- `Code text`: `` `code` ``
- [Links](https://example.com): `[text](url)`

### Emojis Used
- 🟢 BUY signals / System online
- 🔴 SELL signals / System offline
- 💚 Profitable trades
- ❌ Losing trades
- 🚨 Critical errors
- ⚠️ Warnings
- 📊 Daily summaries
- ⭐ Confidence indicators

### Example Formatted Message
```
🟢 *TRADE SIGNAL* 🟢

📊 *Symbol:* BTCUSDT
📈 *Direction:* BUY
💰 *Entry Price:* $50,000.00
🛑 *Stop Loss:* $48,000.00
🎯 *Take Profit:* $52,000.00 / $54,000.00
📏 *Position Size:* 0.1000
⭐⭐⭐⭐ *Confidence:* 85.0%

💡 *Reason:* SMA divergence bullish signal

🕐 *Time:* 2024-01-01 12:00:00

📋 *Analysis:*
• 4h: bullish
• 1h: pullback
```

## Advanced Features

### Message Queuing and Retry Logic

The NotificationManager includes automatic retry logic:

```python
# Failed messages are automatically queued and retried
# Check queue status
status = manager.get_queue_status()
print(f"Queue size: {status['queue_size']}")
print(f"Processor running: {status['processor_running']}")

# Clear queue if needed
cleared_count = manager.clear_queue()
print(f"Cleared {cleared_count} messages")
```

### Rate Limiting

Automatic rate limiting respects Telegram's API limits:
- Maximum 30 messages per second
- Built-in 100ms delay between messages
- Automatic backoff on rate limit errors

### Priority System

```python
from src.services.notification_manager import NotificationPriority

# Send high priority message
manager.send_custom_notification(
    "Critical system alert!",
    NotificationPriority.CRITICAL
)

# Send low priority message
manager.send_custom_notification(
    "System maintenance scheduled",
    NotificationPriority.LOW
)
```

## Error Handling

### Connection Issues
```python
# Test connection before critical operations
if not manager.test_connection():
    print("Telegram connection failed")
    # Handle offline mode or queue messages
```

### API Errors
The manager handles various Telegram API errors:
- Invalid bot token
- Chat not found
- Message too long
- Rate limiting
- Network timeouts

### Retry Logic
- Automatic retry with exponential backoff
- Maximum 3 retry attempts per message
- Failed messages are queued for later retry
- Graceful degradation on persistent failures

## Security Best Practices

### Bot Token Security
1. **Never commit bot tokens to version control**
2. **Use environment variables in production**
3. **Regenerate tokens if compromised**
4. **Restrict bot permissions to minimum required**

### Chat Security
1. **Use private chats when possible**
2. **Be careful with group chat IDs**
3. **Monitor who has access to your bot**
4. **Don't share sensitive trading data in public groups**

## Troubleshooting

### Common Issues

#### 1. Bot Token Invalid
```
Error: Failed to authenticate with Telegram Bot API
```
**Solutions:**
- Verify bot token format (should contain one colon)
- Check if token was copied correctly
- Regenerate token with @BotFather if needed

#### 2. Chat Not Found
```
Error: Chat not found
```
**Solutions:**
- Verify chat ID is correct
- Start a conversation with the bot first
- For groups, ensure bot is added to the group

#### 3. Forbidden Error
```
Error: Forbidden: bot was blocked by the user
```
**Solutions:**
- Unblock the bot in Telegram
- Start a new conversation with the bot
- Check if bot was removed from group

#### 4. Message Too Long
```
Error: Message is too long
```
**Solutions:**
- Telegram has a 4096 character limit
- Split long messages into multiple parts
- Summarize content for notifications

#### 5. Rate Limiting
```
Error: Too Many Requests
```
**Solutions:**
- Built-in rate limiting should prevent this
- Reduce message frequency if needed
- Check for message loops

### Debug Mode

Enable debug logging to troubleshoot issues:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

manager = NotificationManager(config)
# Debug information will be printed
```

## Integration Examples

### With Risk Manager
```python
from src.services.risk_manager import RiskManager
from src.services.notification_manager import NotificationManager

risk_manager = RiskManager(config)
notification_manager = NotificationManager(config)

# Validate and notify about signals
validation = risk_manager.validate_trade_signal(signal, account_balance)
if validation["valid"]:
    notification_manager.send_signal_notification(signal)
else:
    notification_manager.send_error_notification(
        f"Signal validation failed: {', '.join(validation['reasons'])}",
        "WARNING"
    )
```

### With Trade Logger
```python
from src.services.trade_logger import TradeLogger
from src.services.notification_manager import NotificationManager

trade_logger = TradeLogger(config)
notification_manager = NotificationManager(config)

# Log and notify about trades
if trade_logger.log_trade_result(trade):
    notification_manager.send_trade_result_notification(trade)
else:
    notification_manager.send_error_notification(
        "Failed to log trade to Google Sheets",
        "ERROR"
    )
```

## Demo Script

Run the demo script to test your setup:

```bash
# Set environment variables
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="your_chat_id"

# Run demo
python examples/notification_manager_demo.py
```

This will:
1. Test authentication
2. Send various notification types
3. Demonstrate message formatting
4. Show queue management
5. Display results

## Performance Considerations

### Message Batching
For high-frequency notifications, consider batching:

```python
# Instead of sending individual notifications
# Consider summarizing multiple events
summary_message = f"""
📊 *Batch Update*

• 3 new signals generated
• 2 trades executed
• 1 position closed

Last update: {datetime.now().strftime('%H:%M:%S')}
"""

manager.send_custom_notification(summary_message)
```

### Queue Management
Monitor queue size to prevent memory issues:

```python
status = manager.get_queue_status()
if status['queue_size'] > 100:
    # Clear old messages or reduce notification frequency
    manager.clear_queue()
```

## Support

For issues with Telegram integration:

1. Check the troubleshooting section above
2. Verify your bot setup with @BotFather
3. Test with the demo script
4. Check Telegram API status

## References

- [Telegram Bot API Documentation](https://core.telegram.org/bots/api)
- [BotFather Commands](https://core.telegram.org/bots#6-botfather)
- [Telegram Markdown Formatting](https://core.telegram.org/bots/api#markdown-style)