# SMA Divergence Trading System

An automated cryptocurrency trading system that uses Simple Moving Average (SMA) divergence to identify trend direction and find optimal entry points through pullback analysis.

## Project Structure

```
├── src/                    # Source code
│   ├── models/            # Data models
│   ├── services/          # External integrations and business logic
│   ├── utils/             # Utility functions and helpers
│   ├── config.py          # Configuration management
│   └── main.py            # Main application entry point
├── config/                # Configuration files
│   └── config.yaml        # Main configuration file
├── credentials/           # API credentials (gitignored)
├── tests/                 # Test files
├── logs/                  # Application logs
├── .env.example           # Environment variables template
└── pyproject.toml         # Project dependencies and metadata
```

## Features

- **Multi-timeframe Analysis**: Uses larger timeframes (4h/daily) for trend identification and smaller timeframes (1h/15m) for entry signals
- **SMA Divergence Strategy**: Identifies trends using SMA 30 > SMA 45 > SMA 60 pattern
- **Risk Management**: Comprehensive position sizing, stop-loss, and take-profit calculations
- **External Integrations**: 
  - Binance API for market data
  - Google Sheets for trade logging
  - Telegram for real-time notifications
- **Backtesting**: Historical strategy validation
- **Configuration Management**: YAML-based configuration with environment variable overrides

## Setup

### 1. Install Dependencies

This project uses [uv](https://docs.astral.sh/uv/) for dependency management:

```bash
# Install all dependencies
uv sync

# Install with development dependencies
uv sync --extra dev
```

### 2. Configuration

1. Copy the environment template:
```bash
cp .env.example .env
```

2. Edit `.env` with your API credentials:
```bash
# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_CHAT_ID=your_telegram_chat_id_here

# Google Sheets Configuration  
GOOGLE_SHEETS_SPREADSHEET_ID=your_google_sheets_spreadsheet_id_here
```

3. Place your Google Sheets credentials JSON file in `credentials/google_sheets_credentials.json`

4. Customize trading parameters in `config/config.yaml` if needed

### 3. Run the Application

```bash
# Run the main application
uv run python src/main.py

# Run tests
uv run pytest tests/ -v

# Run with coverage
uv run pytest tests/ --cov=src --cov-report=html
```

## Configuration

The system uses a hierarchical configuration approach:

1. **Default values** in the code
2. **YAML configuration** file (`config/config.yaml`)
3. **Environment variables** (`.env` file) - highest priority

### Key Configuration Parameters

- **Trading Pairs**: Cryptocurrencies to monitor (default: BTC, ETH, BNB, ADA)
- **SMA Periods**: Fast (30), Medium (45), Slow (60)
- **Timeframes**: Trend analysis (4h), Entry signals (1h)
- **Risk Management**: Risk per trade (2%), Max daily loss (6%), Max drawdown (15%)

## Dependencies

### Core Runtime Dependencies
- `pandas` - Data manipulation and analysis
- `numpy` - Numerical computing
- `python-binance` - Binance API integration
- `gspread` - Google Sheets integration
- `python-telegram-bot` - Telegram notifications
- `pyyaml` - YAML configuration parsing
- `pydantic` - Data validation and settings management

### Development Dependencies
- `pytest` - Testing framework
- `pytest-cov` - Test coverage reporting
- `black` - Code formatting
- `ruff` - Linting and code analysis

## Testing

The project includes comprehensive tests for configuration management and core functionality:

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run with coverage report
uv run pytest --cov=src --cov-report=html
```

## Development Status

This project is currently in the initial setup phase. The following components have been implemented:

- ✅ Project structure and dependencies
- ✅ Configuration management system
- ✅ Logging infrastructure
- ✅ Basic testing framework
- ⏳ Data models (next task)
- ⏳ Binance integration
- ⏳ Technical analysis engine
- ⏳ Signal generation system
- ⏳ Risk management
- ⏳ External integrations (Google Sheets, Telegram)

## License

This project is for educational and research purposes.