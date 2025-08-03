# Design Document

## Overview

The SMA Divergence Trading System is a comprehensive automated cryptocurrency trading strategy designed for Binance markets. The system employs a multi-timeframe approach using Simple Moving Average (SMA) divergence to identify trend direction on larger timeframes (daily/4-hour) and seeks pullback opportunities on smaller timeframes (1-hour/15-minute) for optimal entry points.

The architecture follows a modular design pattern with clear separation of concerns, enabling maintainability, testability, and extensibility. The system operates without direct trading execution but provides comprehensive logging to Google Sheets and real-time notifications via Telegram.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    A[Configuration Manager] --> B[Data Manager]
    B --> C[Market Data Fetcher]
    C --> D[Technical Analysis Engine]
    D --> E[Signal Generator]
    E --> F[Risk Manager]
    F --> G[Trade Logger]
    F --> H[Notification Manager]
    G --> I[Google Sheets API]
    H --> J[Telegram Bot API]
    
    subgraph "External APIs"
        K[Binance API]
        I
        J
    end
    
    C --> K
    G --> I
    H --> J
```

### Core Components

1. **Configuration Manager**: Centralized configuration handling
2. **Data Manager**: Market data collection and management
3. **Technical Analysis Engine**: SMA calculations and trend analysis
4. **Signal Generator**: Entry/exit signal generation
5. **Risk Manager**: Position sizing and risk controls
6. **Trade Logger**: Google Sheets integration for logging
7. **Notification Manager**: Telegram notifications
8. **Backtesting Engine**: Historical strategy validation

## Components and Interfaces

### 1. Configuration Manager

**Purpose**: Manages all system configuration parameters from JSON/YAML files.

**Key Responsibilities**:
- Load and validate configuration files
- Provide default values for missing parameters
- Support hot-reloading of configuration changes
- Validate parameter ranges and types

**Interface**:
```python
class ConfigManager:
    def load_config(self, config_path: str) -> Dict
    def get_trading_pairs(self) -> List[str]
    def get_sma_periods(self) -> Tuple[int, int, int]
    def get_risk_parameters(self) -> Dict
    def get_timeframes(self) -> Dict
    def validate_config(self, config: Dict) -> bool
```

### 2. Data Manager

**Purpose**: Handles all market data operations including fetching, caching, and synchronization.

**Key Responsibilities**:
- Fetch historical and real-time data from Binance
- Implement data caching and storage
- Handle API rate limiting and error recovery
- Maintain data integrity across timeframes

**Interface**:
```python
class DataManager:
    def fetch_historical_data(self, symbol: str, interval: str, limit: int) -> pd.DataFrame
    def get_real_time_data(self, symbol: str) -> Dict
    def update_data_cache(self, symbol: str, timeframe: str) -> None
    def validate_data_integrity(self, data: pd.DataFrame) -> bool
    def handle_missing_data(self, symbol: str, timeframe: str) -> pd.DataFrame
```

### 3. Technical Analysis Engine

**Purpose**: Performs all technical analysis calculations including SMA computation and trend identification.

**Key Responsibilities**:
- Calculate SMA values for multiple periods
- Identify trend direction using SMA divergence
- Detect pullback patterns on smaller timeframes
- Provide technical indicators for decision making

**Interface**:
```python
class TechnicalAnalysisEngine:
    def calculate_sma(self, data: pd.DataFrame, period: int) -> pd.Series
    def identify_trend_direction(self, sma_30: float, sma_45: float, sma_60: float) -> str
    def detect_pullback(self, data: pd.DataFrame, trend: str) -> bool
    def calculate_atr(self, data: pd.DataFrame, period: int) -> float
    def find_swing_levels(self, data: pd.DataFrame) -> Dict
```

### 4. Signal Generator

**Purpose**: Generates trading signals based on technical analysis and market conditions.

**Key Responsibilities**:
- Combine multi-timeframe analysis
- Generate entry and exit signals
- Validate signal quality and strength
- Filter signals based on market conditions

**Interface**:
```python
class SignalGenerator:
    def generate_entry_signal(self, symbol: str) -> Optional[TradingSignal]
    def generate_exit_signal(self, position: Position) -> Optional[TradingSignal]
    def validate_signal_strength(self, signal: TradingSignal) -> float
    def filter_signals(self, signals: List[TradingSignal]) -> List[TradingSignal]
```

### 5. Risk Manager

**Purpose**: Implements comprehensive risk management including position sizing and stop-loss calculations.

**Key Responsibilities**:
- Calculate position sizes based on account balance and risk percentage
- Set stop-loss and take-profit levels
- Monitor drawdown and implement circuit breakers
- Enforce daily loss limits

**Interface**:
```python
class RiskManager:
    def calculate_position_size(self, account_balance: float, risk_pct: float, stop_distance: float) -> float
    def set_stop_loss(self, entry_price: float, direction: str, atr: float) -> float
    def set_take_profit(self, entry_price: float, stop_loss: float, risk_reward: float) -> float
    def check_daily_limits(self, current_loss: float) -> bool
    def monitor_drawdown(self, account_balance: float, peak_balance: float) -> bool
```

### 6. Trade Logger

**Purpose**: Handles all logging operations to Google Sheets for trade tracking and analysis.

**Key Responsibilities**:
- Log trade signals and executions
- Maintain performance statistics
- Handle Google Sheets API authentication
- Implement retry logic for failed uploads

**Interface**:
```python
class TradeLogger:
    def log_signal(self, signal: TradingSignal) -> None
    def log_trade_result(self, trade: CompletedTrade) -> None
    def log_daily_summary(self, summary: DailySummary) -> None
    def update_performance_metrics(self, metrics: PerformanceMetrics) -> None
    def authenticate_google_sheets(self) -> None
```

### 7. Notification Manager

**Purpose**: Manages all Telegram notifications for real-time system monitoring.

**Key Responsibilities**:
- Send trade signal notifications
- Alert on system errors and warnings
- Provide daily performance summaries
- Handle notification queuing and retry logic

**Interface**:
```python
class NotificationManager:
    def send_signal_notification(self, signal: TradingSignal) -> None
    def send_trade_result(self, trade: CompletedTrade) -> None
    def send_error_alert(self, error: Exception, context: str) -> None
    def send_daily_summary(self, summary: DailySummary) -> None
    def queue_notification(self, message: str) -> None
```

## Data Models

### Core Data Structures

```python
@dataclass
class TradingSignal:
    symbol: str
    direction: str  # 'BUY' or 'SELL'
    entry_price: float
    stop_loss: float
    take_profit: List[float]
    position_size: float
    confidence: float
    timestamp: datetime
    reason: str
    timeframe_analysis: Dict

@dataclass
class Position:
    symbol: str
    direction: str
    entry_price: float
    position_size: float
    stop_loss: float
    take_profit: List[float]
    entry_time: datetime
    unrealized_pnl: float

@dataclass
class CompletedTrade:
    symbol: str
    direction: str
    entry_price: float
    exit_price: float
    position_size: float
    pnl_usdt: float
    pnl_percentage: float
    duration: timedelta
    exit_reason: str
    entry_time: datetime
    exit_time: datetime

@dataclass
class MarketData:
    symbol: str
    timeframe: str
    open: List[float]
    high: List[float]
    low: List[float]
    close: List[float]
    volume: List[float]
    timestamp: List[datetime]

@dataclass
class PerformanceMetrics:
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    average_win: float
    average_loss: float
    profit_factor: float
    max_drawdown: float
    sharpe_ratio: float
    total_return: float
```

### Configuration Schema

```python
@dataclass
class TradingConfig:
    # Trading pairs
    symbols: List[str] = field(default_factory=lambda: ['BTCUSDT', 'ETHUSDT', 'BNBUSDT'])
    
    # SMA periods
    sma_fast: int = 30
    sma_medium: int = 45
    sma_slow: int = 60
    
    # Timeframes
    trend_timeframe: str = '4h'  # or '1d'
    entry_timeframe: str = '1h'  # or '15m'
    
    # Risk management
    risk_per_trade: float = 0.02  # 2%
    max_daily_loss: float = 0.06  # 6%
    max_drawdown: float = 0.15   # 15%
    
    # Stop loss and take profit
    atr_multiplier: float = 2.0
    risk_reward_ratios: List[float] = field(default_factory=lambda: [2.0, 3.0])
    
    # API credentials
    google_sheets_credentials: str = 'credentials.json'
    telegram_bot_token: str = ''
    telegram_chat_id: str = ''
    
    # Backtesting
    backtest_start_date: str = '2023-01-01'
    backtest_end_date: str = '2024-01-01'
```

## Error Handling

### Error Categories and Strategies

1. **Network Errors**:
   - Implement exponential backoff retry logic
   - Maximum retry attempts: 3
   - Fallback to cached data when available

2. **API Rate Limiting**:
   - Implement request throttling
   - Queue requests during rate limit periods
   - Use WebSocket connections for real-time data

3. **Data Validation Errors**:
   - Validate all incoming data before processing
   - Log data quality issues
   - Skip corrupted data points

4. **Configuration Errors**:
   - Validate configuration on startup
   - Use default values for missing parameters
   - Alert user of configuration issues

5. **External Service Failures**:
   - Queue operations for retry when services recover
   - Maintain local backups of critical data
   - Graceful degradation of non-critical features

### Error Recovery Mechanisms

```python
class ErrorHandler:
    def handle_network_error(self, error: Exception, operation: str) -> bool
    def handle_rate_limit(self, retry_after: int) -> None
    def handle_data_error(self, data: Any, source: str) -> Any
    def handle_api_error(self, error: Exception, endpoint: str) -> None
    def log_error(self, error: Exception, context: Dict) -> None
```

## Testing Strategy

### Unit Testing

- **Coverage Target**: 90%+ code coverage
- **Framework**: pytest with fixtures for mock data
- **Test Categories**:
  - Technical analysis calculations
  - Signal generation logic
  - Risk management functions
  - Data validation routines

### Integration Testing

- **API Integration**: Mock Binance API responses
- **Google Sheets**: Test with sandbox spreadsheet
- **Telegram**: Test with dedicated test bot
- **End-to-End**: Complete signal generation to notification flow

### Backtesting Framework

- **Historical Data**: Use 2+ years of Binance historical data
- **Performance Metrics**: Comprehensive strategy evaluation
- **Parameter Optimization**: Grid search for optimal parameters
- **Walk-Forward Analysis**: Time-based validation

### Test Data Management

```python
class TestDataManager:
    def generate_mock_market_data(self, symbol: str, days: int) -> pd.DataFrame
    def create_test_signals(self, count: int) -> List[TradingSignal]
    def mock_binance_responses(self) -> Dict
    def setup_test_environment(self) -> None
```

## Performance Considerations

### Optimization Strategies

1. **Data Caching**:
   - Redis for real-time data caching
   - Local file system for historical data
   - Intelligent cache invalidation

2. **Asynchronous Operations**:
   - Async API calls to external services
   - Concurrent processing of multiple symbols
   - Non-blocking notification sending

3. **Memory Management**:
   - Efficient pandas DataFrame operations
   - Garbage collection for large datasets
   - Memory-mapped files for historical data

4. **CPU Optimization**:
   - Vectorized calculations using NumPy
   - Parallel processing for backtesting
   - Optimized technical indicator calculations

### Monitoring and Metrics

```python
class PerformanceMonitor:
    def track_api_latency(self, endpoint: str, duration: float) -> None
    def monitor_memory_usage(self) -> Dict
    def track_processing_time(self, operation: str, duration: float) -> None
    def generate_performance_report(self) -> Dict
```

## Security Considerations

### API Security

- **Credentials Management**: Environment variables or secure key storage
- **API Key Rotation**: Regular rotation of Binance API keys
- **Rate Limiting**: Respect all API rate limits
- **HTTPS Only**: All external communications over HTTPS

### Data Protection

- **Sensitive Data**: Encrypt stored credentials and API keys
- **Logging**: Avoid logging sensitive information
- **Access Control**: Restrict file system permissions
- **Audit Trail**: Log all system actions for security review

### Operational Security

```python
class SecurityManager:
    def encrypt_credentials(self, credentials: Dict) -> str
    def validate_api_permissions(self, api_key: str) -> bool
    def audit_log_action(self, action: str, user: str, details: Dict) -> None
    def check_system_integrity(self) -> bool
```

## Deployment Architecture

### Production Environment

- **Operating System**: Linux (Ubuntu 20.04+)
- **Python Version**: 3.9+
- **Process Management**: systemd service
- **Logging**: Structured logging with log rotation
- **Monitoring**: Health checks and alerting

### Development Environment

- **Virtual Environment**: venv or conda
- **Development Tools**: Black, flake8, mypy
- **Testing**: pytest with coverage reporting
- **Documentation**: Sphinx for API documentation

### Configuration Management

```yaml
# config.yaml
trading:
  symbols: ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']
  sma_periods: [30, 45, 60]
  timeframes:
    trend: '4h'
    entry: '1h'
  
risk_management:
  risk_per_trade: 0.02
  max_daily_loss: 0.06
  atr_multiplier: 2.0
  
external_services:
  google_sheets:
    credentials_file: 'credentials.json'
    spreadsheet_id: 'your_spreadsheet_id'
  telegram:
    bot_token: 'your_bot_token'
    chat_id: 'your_chat_id'
```

This design provides a robust, scalable, and maintainable foundation for the SMA divergence trading system, ensuring all requirements are met while maintaining high code quality and operational reliability.