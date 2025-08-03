# Google Sheets Integration Guide

This guide explains how to set up and use the Google Sheets integration for trade logging in the SMA Divergence Trading System.

## Overview

The TradeLogger class provides comprehensive integration with Google Sheets API to log:
- Trade signals with detailed analysis
- Trade results with P&L calculations
- Daily trading summaries
- Performance metrics and statistics

## Prerequisites

1. **Google Cloud Project**: Create a project in Google Cloud Console
2. **Google Sheets API**: Enable the Google Sheets API for your project
3. **Service Account**: Create a service account with appropriate permissions
4. **Credentials File**: Download the service account credentials JSON file

## Setup Instructions

### 1. Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Note your project ID

### 2. Enable Google Sheets API

1. In the Google Cloud Console, go to "APIs & Services" > "Library"
2. Search for "Google Sheets API"
3. Click on it and press "Enable"
4. Also enable "Google Drive API" (required for creating spreadsheets)

### 3. Create Service Account

1. Go to "APIs & Services" > "Credentials"
2. Click "Create Credentials" > "Service Account"
3. Fill in the service account details:
   - Name: `trading-system-logger`
   - Description: `Service account for trading system Google Sheets integration`
4. Click "Create and Continue"
5. Skip role assignment (optional for this use case)
6. Click "Done"

### 4. Generate Credentials

1. In the Credentials page, find your service account
2. Click on the service account email
3. Go to the "Keys" tab
4. Click "Add Key" > "Create New Key"
5. Select "JSON" format
6. Download the file and save it as `credentials.json` in your project root

### 5. Configure Permissions

The service account needs access to create and modify spreadsheets:

1. **Option A**: Share specific spreadsheets with the service account email
2. **Option B**: Use Google Drive API to create spreadsheets (recommended)

## Configuration

Update your `config.yaml` or `config.json` file:

```yaml
# Google Sheets Integration
google_sheets_credentials: "credentials.json"
```

Or set environment variable:
```bash
export TRADING_GOOGLE_SHEETS_CREDENTIALS="credentials.json"
```

## Usage

### Basic Usage

```python
from src.config import TradingConfig
from src.services.trade_logger import TradeLogger

# Initialize
config = TradingConfig()
logger = TradeLogger(config)

# Set up spreadsheet
logger.initialize_spreadsheet("My Trading Log")

# Test connection
if logger.test_connection():
    print("Connected successfully!")
```

### Logging Trade Signals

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

logger.log_trade_signal(signal)
```

### Logging Trade Results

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

logger.log_trade_result(trade, "TRADE_001")
```

### Logging Daily Summary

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

logger.log_daily_summary(daily_summary)
```

### Retrieving Statistics

```python
# Get recent trade statistics
stats = logger.get_trade_statistics(30)  # Last 30 days
print(f"Win Rate: {stats['win_rate']:.2f}%")
print(f"Total P&L: ${stats['total_pnl']:.2f}")

# Get recent signals
recent_signals = logger.get_recent_signals(10)
for signal in recent_signals:
    print(f"{signal['Symbol']} {signal['Direction']} - {signal['Status']}")
```

## Spreadsheet Structure

The TradeLogger creates four worksheets:

### 1. Trade Signals
- Timestamp, Symbol, Direction, Entry Price
- Stop Loss, Take Profit levels, Position Size
- Confidence, Reason, Timeframe Analysis, Status

### 2. Trade Results
- Entry/Exit Timestamps, Symbol, Direction
- Entry/Exit Prices, Position Size
- P&L (USDT and %), Duration, Exit Reason, Trade ID

### 3. Daily Summary
- Date, Signal/Trade counts, Win/Loss counts
- Total P&L, Win Rate, Largest Win/Loss
- Max Drawdown, Notes

### 4. Performance Metrics
- Date, Total Trades, Win Rate, Profit Factor
- Average Win/Loss, Max Drawdown, Sharpe Ratio
- Total Return, Account Balance

## Error Handling

The TradeLogger includes robust error handling:

### Retry Logic
- Automatic retry with exponential backoff
- Configurable retry attempts (default: 3)
- Graceful degradation on persistent failures

### Connection Issues
```python
# Test connection before critical operations
if not logger.test_connection():
    print("Connection failed - check credentials and internet")
    # Handle offline mode or queue operations
```

### API Rate Limits
The logger respects Google Sheets API rate limits:
- Built-in retry logic handles temporary rate limit errors
- Exponential backoff prevents overwhelming the API

## Security Best Practices

### Credentials Security
1. **Never commit credentials to version control**
2. **Use environment variables in production**
3. **Restrict service account permissions**
4. **Regularly rotate service account keys**

### Access Control
1. **Share spreadsheets only with necessary users**
2. **Use view-only permissions for stakeholders**
3. **Monitor spreadsheet access logs**

## Troubleshooting

### Common Issues

#### 1. Authentication Errors
```
Error: Failed to authenticate with Google Sheets API
```
**Solutions:**
- Verify credentials file path and format
- Check service account permissions
- Ensure APIs are enabled

#### 2. Permission Denied
```
Error: The caller does not have permission
```
**Solutions:**
- Share spreadsheet with service account email
- Check Google Drive API is enabled
- Verify service account has necessary roles

#### 3. Quota Exceeded
```
Error: Quota exceeded for quota metric
```
**Solutions:**
- Implement request batching
- Add delays between operations
- Check API quotas in Google Cloud Console

#### 4. Spreadsheet Not Found
```
Error: Spreadsheet not found
```
**Solutions:**
- Verify spreadsheet name
- Check if spreadsheet was deleted
- Ensure service account has access

### Debug Mode

Enable debug logging to troubleshoot issues:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

logger = TradeLogger(config)
# Debug information will be printed
```

## Performance Optimization

### Batch Operations
For high-frequency logging, consider batching operations:

```python
# Instead of multiple individual calls
signals = [signal1, signal2, signal3]
for signal in signals:
    logger.log_trade_signal(signal)

# Consider implementing batch logging (future enhancement)
```

### Caching
The logger caches worksheet references to avoid repeated API calls.

### Rate Limiting
Built-in rate limiting prevents API quota exhaustion.

## Integration Examples

### With Risk Manager
```python
from src.services.risk_manager import RiskManager
from src.services.trade_logger import TradeLogger

risk_manager = RiskManager(config)
trade_logger = TradeLogger(config)

# Validate and log signal
validation = risk_manager.validate_trade_signal(signal, account_balance)
if validation["valid"]:
    trade_logger.log_trade_signal(signal)
```

### With Signal Generator
```python
from src.services.signal_generator import SignalGenerator
from src.services.trade_logger import TradeLogger

signal_generator = SignalGenerator(config)
trade_logger = TradeLogger(config)

# Generate and log signals
signals = signal_generator.generate_signals(market_data)
for signal in signals:
    trade_logger.log_trade_signal(signal)
```

## Demo Script

Run the demo script to test your setup:

```bash
python examples/trade_logger_demo.py
```

This will:
1. Test authentication
2. Create a demo spreadsheet
3. Log sample data
4. Retrieve statistics
5. Display results

## Support

For issues with Google Sheets integration:

1. Check the troubleshooting section above
2. Verify your Google Cloud setup
3. Test with the demo script
4. Check the integration tests

## References

- [Google Sheets API Documentation](https://developers.google.com/sheets/api)
- [gspread Library Documentation](https://docs.gspread.org/)
- [Google Cloud Service Accounts](https://cloud.google.com/iam/docs/service-accounts)