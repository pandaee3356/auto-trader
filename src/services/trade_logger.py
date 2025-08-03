"""
Trade Logger for Google Sheets integration.

This module provides comprehensive trade logging functionality including
Google Sheets API authentication, trade signal logging, and performance tracking.
"""

import json
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import gspread
from google.oauth2.service_account import Credentials

from ..config import TradingConfig
from ..models.data_models import CompletedTrade, TradingSignal

logger = logging.getLogger(__name__)


class TradeLogger:
    """
    Trade logger with Google Sheets integration.

    This class provides:
    - Google Sheets API authentication and connection management
    - Trade signal logging with detailed information
    - Trade result logging with P&L calculations
    - Daily summary logging with performance statistics
    - Retry logic for failed API calls with exponential backoff
    """

    def __init__(self, config: TradingConfig):
        """
        Initialize the trade logger.

        Args:
            config: Trading configuration containing Google Sheets credentials
        """
        self.config = config
        self.client = None
        self.spreadsheet = None
        self.worksheets = {}

        # Retry configuration
        self.max_retries = 3
        self.base_delay = 1.0
        self.max_delay = 60.0

        # Initialize connection
        self._authenticate()

    def _authenticate(self) -> None:
        """
        Authenticate with Google Sheets API using service account credentials.

        Raises:
            ValueError: If credentials file is invalid or missing
            Exception: If authentication fails
        """
        try:
            # Load service account credentials
            credentials_path = self.config.google_sheets_credentials

            if not credentials_path:
                raise ValueError("Google Sheets credentials path not configured")

            # Define required scopes
            scopes = [
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ]

            # Create credentials from service account file
            credentials = Credentials.from_service_account_file(
                credentials_path, scopes=scopes
            )

            # Initialize gspread client
            self.client = gspread.authorize(credentials)

            logger.info("Successfully authenticated with Google Sheets API")

        except FileNotFoundError:
            logger.error(f"Credentials file not found: {credentials_path}")
            raise ValueError(f"Credentials file not found: {credentials_path}")
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON in credentials file: {credentials_path}")
            raise ValueError(f"Invalid JSON in credentials file: {credentials_path}")
        except Exception as e:
            logger.error(f"Failed to authenticate with Google Sheets API: {e}")
            raise

    def _get_or_create_spreadsheet(self, spreadsheet_name: str) -> gspread.Spreadsheet:
        """
        Get existing spreadsheet or create a new one.

        Args:
            spreadsheet_name: Name of the spreadsheet

        Returns:
            Google Sheets spreadsheet object

        Raises:
            Exception: If spreadsheet operations fail
        """
        try:
            # Try to open existing spreadsheet
            spreadsheet = self.client.open(spreadsheet_name)
            logger.info(f"Opened existing spreadsheet: {spreadsheet_name}")
            return spreadsheet

        except gspread.SpreadsheetNotFound:
            # Create new spreadsheet
            logger.info(f"Creating new spreadsheet: {spreadsheet_name}")
            spreadsheet = self.client.create(spreadsheet_name)

            # Share with the service account email (optional)
            # This ensures the spreadsheet is accessible
            try:
                service_account_email = self.client.auth.service_account_email
                spreadsheet.share(
                    service_account_email, perm_type="user", role="writer"
                )
            except Exception as e:
                logger.warning(f"Could not share spreadsheet: {e}")

            return spreadsheet

    def _get_or_create_worksheet(
        self, worksheet_name: str, headers: List[str]
    ) -> gspread.Worksheet:
        """
        Get existing worksheet or create a new one with headers.

        Args:
            worksheet_name: Name of the worksheet
            headers: List of column headers

        Returns:
            Google Sheets worksheet object
        """
        try:
            # Try to get existing worksheet
            worksheet = self.spreadsheet.worksheet(worksheet_name)
            logger.debug(f"Found existing worksheet: {worksheet_name}")

        except gspread.WorksheetNotFound:
            # Create new worksheet
            logger.info(f"Creating new worksheet: {worksheet_name}")
            worksheet = self.spreadsheet.add_worksheet(
                title=worksheet_name, rows=1000, cols=len(headers)
            )

            # Add headers
            worksheet.append_row(headers)

            # Format headers (bold)
            worksheet.format("1:1", {"textFormat": {"bold": True}})

        # Cache worksheet
        self.worksheets[worksheet_name] = worksheet
        return worksheet

    def _retry_operation(self, operation, *args, **kwargs) -> Any:
        """
        Execute operation with exponential backoff retry logic.

        Args:
            operation: Function to execute
            *args: Positional arguments for the operation
            **kwargs: Keyword arguments for the operation

        Returns:
            Result of the operation

        Raises:
            Exception: If all retry attempts fail
        """
        last_exception = None
        delay = self.base_delay

        for attempt in range(self.max_retries + 1):
            try:
                return operation(*args, **kwargs)

            except Exception as e:
                last_exception = e

                if attempt == self.max_retries:
                    logger.error(
                        f"Operation failed after {self.max_retries + 1} attempts: {e}"
                    )
                    break

                logger.warning(
                    f"Operation failed (attempt {attempt + 1}), retrying in {delay}s: {e}"
                )
                time.sleep(delay)

                # Exponential backoff with jitter
                delay = min(delay * 2, self.max_delay)

        raise last_exception

    def initialize_spreadsheet(
        self, spreadsheet_name: str = "Trading System Log"
    ) -> None:
        """
        Initialize the main spreadsheet and create required worksheets.

        Args:
            spreadsheet_name: Name of the main spreadsheet
        """
        try:
            # Get or create main spreadsheet
            self.spreadsheet = self._retry_operation(
                self._get_or_create_spreadsheet, spreadsheet_name
            )

            # Define worksheet structures
            worksheets_config = {
                "Trade Signals": [
                    "Timestamp",
                    "Symbol",
                    "Direction",
                    "Entry Price",
                    "Stop Loss",
                    "Take Profit 1",
                    "Take Profit 2",
                    "Position Size",
                    "Confidence",
                    "Reason",
                    "Timeframe Analysis",
                    "Status",
                ],
                "Trade Results": [
                    "Entry Timestamp",
                    "Exit Timestamp",
                    "Symbol",
                    "Direction",
                    "Entry Price",
                    "Exit Price",
                    "Position Size",
                    "PnL USDT",
                    "PnL Percentage",
                    "Duration",
                    "Exit Reason",
                    "Trade ID",
                ],
                "Daily Summary": [
                    "Date",
                    "Total Signals",
                    "Trades Executed",
                    "Winning Trades",
                    "Losing Trades",
                    "Total PnL USDT",
                    "Win Rate",
                    "Largest Win",
                    "Largest Loss",
                    "Max Drawdown",
                    "Notes",
                ],
                "Performance Metrics": [
                    "Date",
                    "Total Trades",
                    "Win Rate",
                    "Profit Factor",
                    "Average Win",
                    "Average Loss",
                    "Max Drawdown",
                    "Sharpe Ratio",
                    "Total Return",
                    "Account Balance",
                ],
            }

            # Create or get worksheets
            for worksheet_name, headers in worksheets_config.items():
                self._retry_operation(
                    self._get_or_create_worksheet, worksheet_name, headers
                )

            logger.info(f"Successfully initialized spreadsheet: {spreadsheet_name}")

        except Exception as e:
            logger.error(f"Failed to initialize spreadsheet: {e}")
            raise

    def log_trade_signal(self, signal: TradingSignal) -> bool:
        """
        Log a trade signal to the Trade Signals worksheet.

        Args:
            signal: Trading signal to log

        Returns:
            True if logging was successful, False otherwise
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Trade Signals")
            if not worksheet:
                raise ValueError("Trade Signals worksheet not found")

            # Prepare row data
            row_data = [
                signal.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                signal.symbol,
                signal.direction,
                signal.entry_price,
                signal.stop_loss,
                signal.take_profit[0] if signal.take_profit else "",
                signal.take_profit[1] if len(signal.take_profit) > 1 else "",
                signal.position_size,
                signal.confidence,
                signal.reason,
                json.dumps(signal.timeframe_analysis)
                if signal.timeframe_analysis
                else "",
                "Active",
            ]

            # Log to spreadsheet with retry
            self._retry_operation(worksheet.append_row, row_data)

            logger.info(
                f"Logged trade signal: {signal.symbol} {signal.direction} at {signal.entry_price}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to log trade signal: {e}")
            return False

    def log_trade_result(
        self, trade: CompletedTrade, trade_id: Optional[str] = None
    ) -> bool:
        """
        Log a completed trade result to the Trade Results worksheet.

        Args:
            trade: Completed trade to log
            trade_id: Optional trade identifier

        Returns:
            True if logging was successful, False otherwise
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Trade Results")
            if not worksheet:
                raise ValueError("Trade Results worksheet not found")

            # Prepare row data
            row_data = [
                trade.entry_time.strftime("%Y-%m-%d %H:%M:%S"),
                trade.exit_time.strftime("%Y-%m-%d %H:%M:%S"),
                trade.symbol,
                trade.direction,
                trade.entry_price,
                trade.exit_price,
                trade.position_size,
                trade.pnl_usdt,
                trade.pnl_percentage,
                str(trade.duration),
                trade.exit_reason,
                trade_id or "",
            ]

            # Log to spreadsheet with retry
            self._retry_operation(worksheet.append_row, row_data)

            logger.info(
                f"Logged trade result: {trade.symbol} {trade.direction} "
                f"P&L: ${trade.pnl_usdt:.2f} ({trade.pnl_percentage:.2f}%)"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to log trade result: {e}")
            return False

    def log_daily_summary(self, summary_data: Dict[str, Any]) -> bool:
        """
        Log daily trading summary to the Daily Summary worksheet.

        Args:
            summary_data: Dictionary containing daily summary statistics

        Returns:
            True if logging was successful, False otherwise
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Daily Summary")
            if not worksheet:
                raise ValueError("Daily Summary worksheet not found")

            # Prepare row data
            row_data = [
                summary_data.get("date", datetime.now().strftime("%Y-%m-%d")),
                summary_data.get("total_signals", 0),
                summary_data.get("trades_executed", 0),
                summary_data.get("winning_trades", 0),
                summary_data.get("losing_trades", 0),
                summary_data.get("total_pnl_usdt", 0.0),
                summary_data.get("win_rate", 0.0),
                summary_data.get("largest_win", 0.0),
                summary_data.get("largest_loss", 0.0),
                summary_data.get("max_drawdown", 0.0),
                summary_data.get("notes", ""),
            ]

            # Log to spreadsheet with retry
            self._retry_operation(worksheet.append_row, row_data)

            logger.info(f"Logged daily summary for {summary_data.get('date')}")
            return True

        except Exception as e:
            logger.error(f"Failed to log daily summary: {e}")
            return False

    def log_performance_metrics(self, metrics_data: Dict[str, Any]) -> bool:
        """
        Log performance metrics to the Performance Metrics worksheet.

        Args:
            metrics_data: Dictionary containing performance metrics

        Returns:
            True if logging was successful, False otherwise
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Performance Metrics")
            if not worksheet:
                raise ValueError("Performance Metrics worksheet not found")

            # Prepare row data
            row_data = [
                metrics_data.get("date", datetime.now().strftime("%Y-%m-%d")),
                metrics_data.get("total_trades", 0),
                metrics_data.get("win_rate", 0.0),
                metrics_data.get("profit_factor", 0.0),
                metrics_data.get("average_win", 0.0),
                metrics_data.get("average_loss", 0.0),
                metrics_data.get("max_drawdown", 0.0),
                metrics_data.get("sharpe_ratio", 0.0),
                metrics_data.get("total_return", 0.0),
                metrics_data.get("account_balance", 0.0),
            ]

            # Log to spreadsheet with retry
            self._retry_operation(worksheet.append_row, row_data)

            logger.info(f"Logged performance metrics for {metrics_data.get('date')}")
            return True

        except Exception as e:
            logger.error(f"Failed to log performance metrics: {e}")
            return False

    def update_signal_status(
        self, signal_timestamp: datetime, symbol: str, new_status: str
    ) -> bool:
        """
        Update the status of a trade signal in the Trade Signals worksheet.

        Args:
            signal_timestamp: Timestamp of the signal to update
            symbol: Symbol of the signal
            new_status: New status to set

        Returns:
            True if update was successful, False otherwise
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Trade Signals")
            if not worksheet:
                raise ValueError("Trade Signals worksheet not found")

            # Get all records
            records = self._retry_operation(worksheet.get_all_records)

            # Find the matching signal
            timestamp_str = signal_timestamp.strftime("%Y-%m-%d %H:%M:%S")

            for i, record in enumerate(
                records, start=2
            ):  # Start from row 2 (after headers)
                if (
                    record.get("Timestamp") == timestamp_str
                    and record.get("Symbol") == symbol
                ):
                    # Update status
                    self._retry_operation(
                        worksheet.update_cell,
                        i,
                        12,
                        new_status,  # Status is column 12
                    )

                    logger.info(
                        f"Updated signal status: {symbol} {timestamp_str} -> {new_status}"
                    )
                    return True

            logger.warning(f"Signal not found for update: {symbol} {timestamp_str}")
            return False

        except Exception as e:
            logger.error(f"Failed to update signal status: {e}")
            return False

    def get_recent_signals(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get recent trade signals from the Trade Signals worksheet.

        Args:
            limit: Maximum number of signals to retrieve

        Returns:
            List of recent signals as dictionaries
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Trade Signals")
            if not worksheet:
                raise ValueError("Trade Signals worksheet not found")

            # Get all records
            records = self._retry_operation(worksheet.get_all_records)

            # Return most recent signals
            return records[-limit:] if records else []

        except Exception as e:
            logger.error(f"Failed to get recent signals: {e}")
            return []

    def get_trade_statistics(self, days: int = 30) -> Dict[str, Any]:
        """
        Get trade statistics from the Trade Results worksheet.

        Args:
            days: Number of days to look back

        Returns:
            Dictionary containing trade statistics
        """
        try:
            if not self.spreadsheet:
                raise ValueError("Spreadsheet not initialized")

            worksheet = self.worksheets.get("Trade Results")
            if not worksheet:
                raise ValueError("Trade Results worksheet not found")

            # Get all records
            records = self._retry_operation(worksheet.get_all_records)

            if not records:
                return {"total_trades": 0, "win_rate": 0.0, "total_pnl": 0.0}

            # Filter recent trades
            cutoff_date = datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            cutoff_date = cutoff_date - timedelta(days=days)

            recent_trades = []
            for record in records:
                try:
                    trade_date = datetime.strptime(
                        record.get("Entry Timestamp", ""), "%Y-%m-%d %H:%M:%S"
                    )
                    if trade_date >= cutoff_date:
                        recent_trades.append(record)
                except ValueError:
                    continue

            # Calculate statistics
            total_trades = len(recent_trades)
            winning_trades = sum(
                1 for trade in recent_trades if float(trade.get("PnL USDT", 0)) > 0
            )
            total_pnl = sum(float(trade.get("PnL USDT", 0)) for trade in recent_trades)

            win_rate = (
                (winning_trades / total_trades * 100) if total_trades > 0 else 0.0
            )

            return {
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": total_trades - winning_trades,
                "win_rate": win_rate,
                "total_pnl": total_pnl,
            }

        except Exception as e:
            logger.error(f"Failed to get trade statistics: {e}")
            return {"total_trades": 0, "win_rate": 0.0, "total_pnl": 0.0}

    def test_connection(self) -> bool:
        """
        Test the connection to Google Sheets API.

        Returns:
            True if connection is successful, False otherwise
        """
        try:
            if not self.client:
                return False

            # Try to list spreadsheets (this requires API access)
            self._retry_operation(self.client.list_permissions, self.spreadsheet.id)

            logger.info("Google Sheets connection test successful")
            return True

        except Exception as e:
            logger.error(f"Google Sheets connection test failed: {e}")
            return False

    def close(self) -> None:
        """Clean up resources and close connections."""
        self.client = None
        self.spreadsheet = None
        self.worksheets.clear()
        logger.info("Trade logger closed")
