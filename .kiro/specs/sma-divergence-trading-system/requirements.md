# Requirements Document

## Introduction

This document outlines the requirements for an automated SMA (Simple Moving Average) divergence trading system for Binance cryptocurrency trading. The system will identify trend direction using SMA divergence on larger timeframes (daily/4-hour), find pullback entry points on smaller timeframes (1-hour/15-minute), and execute trades with proper risk management. The system will log all activities to Google Sheets and send notifications via Telegram, providing a complete automated trading solution without requiring API-based trade execution.

## Requirements

### Requirement 1: SMA Divergence Trend Analysis

**User Story:** As a trader, I want the system to identify trend direction using SMA divergence (SMA 30 > SMA 45 > SMA 60) on larger timeframes, so that I can trade in the direction of the overall trend.

#### Acceptance Criteria

1. WHEN the system analyzes price data THEN it SHALL calculate SMA 30, SMA 45, and SMA 60 for the specified larger timeframe (daily or 4-hour)
2. WHEN SMA 30 > SMA 45 > SMA 60 THEN the system SHALL identify the trend as bullish
3. WHEN SMA 30 < SMA 45 < SMA 60 THEN the system SHALL identify the trend as bearish
4. WHEN the SMA values do not form a clear divergence pattern THEN the system SHALL identify the trend as neutral/sideways
5. IF trend direction changes THEN the system SHALL update the trend status and log the change

### Requirement 2: Pullback Entry Point Detection

**User Story:** As a trader, I want the system to identify pullback opportunities on smaller timeframes when the overall trend is established, so that I can enter trades at optimal price levels.

#### Acceptance Criteria

1. WHEN the larger timeframe shows a clear trend direction THEN the system SHALL monitor smaller timeframes (1-hour or 15-minute) for pullback signals
2. WHEN price retraces against the main trend by a configurable percentage THEN the system SHALL identify it as a potential pullback entry
3. WHEN a pullback occurs AND price shows signs of resuming the main trend THEN the system SHALL generate an entry signal
4. IF no clear pullback pattern is detected within a specified time window THEN the system SHALL continue monitoring without generating signals
5. WHEN multiple pullback signals occur simultaneously THEN the system SHALL prioritize based on predefined criteria (strength, timeframe alignment, etc.)

### Requirement 3: Risk Management System

**User Story:** As a trader, I want the system to implement comprehensive risk management including stop-loss, take-profit, and position sizing, so that I can protect my capital and maximize returns.

#### Acceptance Criteria

1. WHEN an entry signal is generated THEN the system SHALL calculate position size based on account balance and risk percentage (configurable, default 2%)
2. WHEN a trade is initiated THEN the system SHALL set a stop-loss level based on recent swing lows/highs or ATR (Average True Range)
3. WHEN a trade is initiated THEN the system SHALL set take-profit levels at configurable risk-reward ratios (default 1:2 and 1:3)
4. WHEN stop-loss or take-profit levels are hit THEN the system SHALL close the position and log the result
5. IF maximum daily loss limit is reached THEN the system SHALL stop generating new signals for the day
6. WHEN account drawdown exceeds a configurable threshold THEN the system SHALL reduce position sizes or halt trading

### Requirement 4: Data Processing and Management

**User Story:** As a trader, I want the system to efficiently process and manage Binance cryptocurrency market data from multiple timeframes, so that the analysis is accurate and timely.

#### Acceptance Criteria

1. WHEN the system starts THEN it SHALL fetch historical price data from Binance API for all required timeframes and cryptocurrency pairs
2. WHEN new price data is available from Binance THEN the system SHALL update all relevant calculations and indicators
3. WHEN Binance data is missing or corrupted THEN the system SHALL handle errors gracefully and log warnings
4. IF Binance data feed is interrupted THEN the system SHALL attempt to reconnect and continue processing
5. WHEN system processes Binance data THEN it SHALL maintain data integrity across all timeframes and ensure synchronization
6. WHEN system connects to Binance THEN it SHALL respect API rate limits and implement proper throttling

### Requirement 5: Google Sheets Integration

**User Story:** As a trader, I want all trading activities, signals, and performance metrics logged to Google Sheets, so that I can track and analyze my trading performance.

#### Acceptance Criteria

1. WHEN a trade signal is generated THEN the system SHALL log entry details (timestamp, cryptocurrency pair, direction, price, reason) to Google Sheets
2. WHEN a trade is closed THEN the system SHALL log exit details (timestamp, exit price, P&L in both crypto and USDT, duration) to Google Sheets
3. WHEN daily trading session ends THEN the system SHALL log daily summary statistics to Google Sheets
4. IF Google Sheets API fails THEN the system SHALL queue the data locally and retry sending when connection is restored
5. WHEN system starts THEN it SHALL authenticate with Google Sheets API and verify write permissions

### Requirement 6: Telegram Notifications

**User Story:** As a trader, I want to receive real-time notifications via Telegram for important trading events, so that I can stay informed about my trading system's activities.

#### Acceptance Criteria

1. WHEN a new trade signal is generated THEN the system SHALL send a Telegram notification with signal details
2. WHEN a trade is closed THEN the system SHALL send a Telegram notification with trade results
3. WHEN system encounters errors or warnings THEN the system SHALL send appropriate Telegram alerts
4. WHEN daily trading session ends THEN the system SHALL send a daily summary via Telegram
5. IF Telegram API fails THEN the system SHALL queue notifications and retry sending when connection is restored

### Requirement 7: Configuration and Customization

**User Story:** As a trader, I want to easily configure trading parameters without modifying code, so that I can adapt the strategy to different market conditions and personal preferences.

#### Acceptance Criteria

1. WHEN system starts THEN it SHALL load configuration from a JSON or YAML file
2. WHEN configuration includes SMA periods THEN the system SHALL use custom values instead of defaults (30, 45, 60)
3. WHEN configuration includes risk parameters THEN the system SHALL apply custom risk percentage, stop-loss, and take-profit settings
4. WHEN configuration includes timeframe settings THEN the system SHALL use specified larger and smaller timeframes
5. WHEN configuration includes cryptocurrency pairs THEN the system SHALL monitor specified Binance trading pairs (e.g., BTC/USDT, ETH/USDT, etc.)
6. IF configuration file is missing or invalid THEN the system SHALL use default values and create a template configuration file

### Requirement 8: Performance Monitoring and Reporting

**User Story:** As a trader, I want the system to track and report performance metrics, so that I can evaluate the strategy's effectiveness and make informed decisions.

#### Acceptance Criteria

1. WHEN trades are executed THEN the system SHALL calculate and track win rate, average profit/loss, and maximum drawdown
2. WHEN system runs THEN it SHALL maintain running statistics for daily, weekly, and monthly performance
3. WHEN requested THEN the system SHALL generate performance reports with key metrics and visualizations
4. WHEN performance degrades below configurable thresholds THEN the system SHALL send alerts and optionally pause trading
5. IF system detects unusual market conditions THEN it SHALL adjust position sizes or temporarily halt trading

### Requirement 9: System Reliability and Error Handling

**User Story:** As a trader, I want the system to be reliable and handle errors gracefully, so that it can run continuously without frequent intervention.

#### Acceptance Criteria

1. WHEN system encounters network errors THEN it SHALL implement exponential backoff retry logic
2. WHEN system crashes or restarts THEN it SHALL recover previous state and continue processing
3. WHEN invalid data is received THEN the system SHALL validate and sanitize inputs before processing
4. IF critical errors occur THEN the system SHALL log detailed error information and send emergency notifications
5. WHEN system runs continuously THEN it SHALL implement proper memory management to prevent memory leaks

### Requirement 10: Binance Integration

**User Story:** As a trader, I want the system to integrate seamlessly with Binance cryptocurrency exchange, so that I can access real-time market data and trading information for crypto pairs.

#### Acceptance Criteria

1. WHEN system initializes THEN it SHALL connect to Binance public API for market data without requiring authentication
2. WHEN fetching price data THEN the system SHALL use Binance REST API for historical data and WebSocket for real-time updates
3. WHEN processing cryptocurrency pairs THEN the system SHALL support major pairs like BTC/USDT, ETH/USDT, BNB/USDT, ADA/USDT, etc.
4. WHEN calculating position sizes THEN the system SHALL consider Binance minimum order quantities and lot sizes for each trading pair
5. IF Binance API returns errors THEN the system SHALL implement proper error handling and retry mechanisms
6. WHEN system processes crypto data THEN it SHALL handle price precision and decimal places according to Binance specifications

### Requirement 11: Backtesting and Strategy Validation

**User Story:** As a trader, I want to backtest the strategy on historical Binance cryptocurrency data, so that I can validate its performance before deploying it live.

#### Acceptance Criteria

1. WHEN backtesting mode is enabled THEN the system SHALL process historical Binance cryptocurrency data and simulate trades
2. WHEN backtesting completes THEN the system SHALL generate comprehensive performance reports with crypto-specific metrics
3. WHEN backtesting runs THEN it SHALL respect the same risk management rules as live trading and Binance trading constraints
4. IF backtesting results show poor performance THEN the system SHALL provide recommendations for parameter adjustments
5. WHEN backtesting different parameter sets THEN the system SHALL compare results and identify optimal configurations for crypto markets