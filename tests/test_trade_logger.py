"""
Unit tests for the TradeLogger class.

This module contains comprehensive tests for Google Sheets integration
including authentication, logging operations, and error handling.
"""

import json
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import gspread
import pytest
from google.oauth2.service_account import Credentials

from src.config import TradingConfig
from src.models.data_models import CompletedTrade, TradingSignal
from src.services.trade_logger import TradeLogger


class TestTradeLogger:
    """Test cases for the TradeLogger class."""

    @pytest.fixture
    def config(self):
        """Create a test configuration."""
        return TradingConfig(google_sheets_credentials="test_credentials.json")

    @pytest.fixture
    def mock_credentials(self):
        """Create mock credentials."""
        mock_creds = Mock(spec=Credentials)
        mock_creds.service_account_email = "test@example.com"
        return mock_creds

    @pytest.fixture
    def mock_client(self):
        """Create mock gspread client."""
        mock_client = Mock(spec=gspread.Client)
        mock_client.auth = Mock()
        mock_client.auth.service_account_email = "test@example.com"
        return mock_client

    @pytest.fixture
    def mock_spreadsheet(self):
        """Create mock spreadsheet."""
        mock_spreadsheet = Mock(spec=gspread.Spreadsheet)
        mock_spreadsheet.id = "test_spreadsheet_id"
        return mock_spreadsheet

    @pytest.fixture
    def mock_worksheet(self):
        """Create mock worksheet."""
        mock_worksheet = Mock(spec=gspread.Worksheet)
        return mock_worksheet

    @pytest.fixture
    def sample_signal(self):
        """Create a sample trading signal."""
        return TradingSignal(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            stop_loss=48000.0,
            take_profit=[52000.0, 54000.0],
            position_size=0.1,
            confidence=0.8,
            timestamp=datetime(2024, 1, 1, 12, 0, 0),
            reason="SMA divergence bullish signal",
            timeframe_analysis={"4h": "bullish", "1h": "pullback"},
        )

    @pytest.fixture
    def sample_trade(self):
        """Create a sample completed trade."""
        return CompletedTrade(
            symbol="BTCUSDT",
            direction="BUY",
            entry_price=50000.0,
            exit_price=52000.0,
            position_size=0.1,
            pnl_usdt=200.0,
            pnl_percentage=4.0,
            duration=timedelta(hours=2),
            exit_reason="Take profit hit",
            entry_time=datetime(2024, 1, 1, 12, 0, 0),
            exit_time=datetime(2024, 1, 1, 14, 0, 0),
        )

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_init_successful_authentication(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
    ):
        """Test successful initialization and authentication."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)

        assert logger.config == config
        assert logger.client == mock_client
        assert logger.max_retries == 3
        assert logger.base_delay == 1.0
        assert logger.max_delay == 60.0

        mock_creds_from_file.assert_called_once_with(
            "test_credentials.json",
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ],
        )
        mock_authorize.assert_called_once_with(mock_credentials)

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_init_missing_credentials_file(
        self, mock_creds_from_file, mock_authorize, config
    ):
        """Test initialization with missing credentials file."""
        mock_creds_from_file.side_effect = FileNotFoundError("File not found")

        with pytest.raises(ValueError, match="Credentials file not found"):
            TradeLogger(config)

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_init_invalid_credentials_file(
        self, mock_creds_from_file, mock_authorize, config
    ):
        """Test initialization with invalid credentials file."""
        mock_creds_from_file.side_effect = json.JSONDecodeError("Invalid JSON", "", 0)

        with pytest.raises(ValueError, match="Invalid JSON in credentials file"):
            TradeLogger(config)

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_init_no_credentials_path(self, mock_creds_from_file, mock_authorize):
        """Test initialization with no credentials path configured."""
        config = TradingConfig(google_sheets_credentials="")

        with pytest.raises(
            ValueError, match="Google Sheets credentials path not configured"
        ):
            TradeLogger(config)

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_or_create_spreadsheet_existing(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
    ):
        """Test getting an existing spreadsheet."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_client.open.return_value = mock_spreadsheet

        logger = TradeLogger(config)
        result = logger._get_or_create_spreadsheet("Test Spreadsheet")

        assert result == mock_spreadsheet
        mock_client.open.assert_called_once_with("Test Spreadsheet")

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_or_create_spreadsheet_new(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
    ):
        """Test creating a new spreadsheet."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_client.open.side_effect = gspread.SpreadsheetNotFound
        mock_client.create.return_value = mock_spreadsheet

        logger = TradeLogger(config)
        result = logger._get_or_create_spreadsheet("New Spreadsheet")

        assert result == mock_spreadsheet
        mock_client.create.assert_called_once_with("New Spreadsheet")
        mock_spreadsheet.share.assert_called_once_with(
            "test@example.com", perm_type="user", role="writer"
        )

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_or_create_worksheet_existing(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test getting an existing worksheet."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_spreadsheet.worksheet.return_value = mock_worksheet

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet

        headers = ["Col1", "Col2", "Col3"]
        result = logger._get_or_create_worksheet("Test Sheet", headers)

        assert result == mock_worksheet
        assert logger.worksheets["Test Sheet"] == mock_worksheet
        mock_spreadsheet.worksheet.assert_called_once_with("Test Sheet")

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_or_create_worksheet_new(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test creating a new worksheet."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_spreadsheet.worksheet.side_effect = gspread.WorksheetNotFound
        mock_spreadsheet.add_worksheet.return_value = mock_worksheet

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet

        headers = ["Col1", "Col2", "Col3"]
        result = logger._get_or_create_worksheet("New Sheet", headers)

        assert result == mock_worksheet
        assert logger.worksheets["New Sheet"] == mock_worksheet
        mock_spreadsheet.add_worksheet.assert_called_once_with(
            title="New Sheet", rows=1000, cols=3
        )
        mock_worksheet.append_row.assert_called_once_with(headers)
        mock_worksheet.format.assert_called_once_with(
            "1:1", {"textFormat": {"bold": True}}
        )

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    @patch("src.services.trade_logger.time.sleep")
    def test_retry_operation_success(
        self,
        mock_sleep,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
    ):
        """Test retry operation with successful execution."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)

        mock_operation = Mock(return_value="success")
        result = logger._retry_operation(mock_operation, "arg1", kwarg1="value1")

        assert result == "success"
        mock_operation.assert_called_once_with("arg1", kwarg1="value1")
        mock_sleep.assert_not_called()

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    @patch("src.services.trade_logger.time.sleep")
    def test_retry_operation_with_retries(
        self,
        mock_sleep,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
    ):
        """Test retry operation with failures and eventual success."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)

        mock_operation = Mock(
            side_effect=[Exception("Error 1"), Exception("Error 2"), "success"]
        )
        result = logger._retry_operation(mock_operation)

        assert result == "success"
        assert mock_operation.call_count == 3
        assert mock_sleep.call_count == 2

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    @patch("src.services.trade_logger.time.sleep")
    def test_retry_operation_max_retries_exceeded(
        self,
        mock_sleep,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
    ):
        """Test retry operation when max retries are exceeded."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)

        mock_operation = Mock(side_effect=Exception("Persistent error"))

        with pytest.raises(Exception, match="Persistent error"):
            logger._retry_operation(mock_operation)

        assert mock_operation.call_count == 4  # Initial + 3 retries
        assert mock_sleep.call_count == 3

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_initialize_spreadsheet(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
    ):
        """Test spreadsheet initialization."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_client.open.return_value = mock_spreadsheet

        # Mock worksheets
        mock_worksheets = {}
        for name in [
            "Trade Signals",
            "Trade Results",
            "Daily Summary",
            "Performance Metrics",
        ]:
            mock_worksheet = Mock(spec=gspread.Worksheet)
            mock_worksheets[name] = mock_worksheet

        mock_spreadsheet.worksheet.side_effect = lambda name: mock_worksheets[name]

        logger = TradeLogger(config)
        logger.initialize_spreadsheet("Test Trading Log")

        assert logger.spreadsheet == mock_spreadsheet
        assert len(logger.worksheets) == 4
        mock_client.open.assert_called_once_with("Test Trading Log")

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_log_trade_signal(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
        sample_signal,
    ):
        """Test logging a trade signal."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Signals"] = mock_worksheet

        result = logger.log_trade_signal(sample_signal)

        assert result is True
        mock_worksheet.append_row.assert_called_once()

        # Check the data that was logged
        logged_data = mock_worksheet.append_row.call_args[0][0]
        assert logged_data[0] == "2024-01-01 12:00:00"  # Timestamp
        assert logged_data[1] == "BTCUSDT"  # Symbol
        assert logged_data[2] == "BUY"  # Direction
        assert logged_data[3] == 50000.0  # Entry price
        assert logged_data[4] == 48000.0  # Stop loss
        assert logged_data[5] == 52000.0  # Take profit 1
        assert logged_data[6] == 54000.0  # Take profit 2
        assert logged_data[7] == 0.1  # Position size
        assert logged_data[8] == 0.8  # Confidence
        assert logged_data[9] == "SMA divergence bullish signal"  # Reason
        assert logged_data[11] == "Active"  # Status

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_log_trade_signal_no_spreadsheet(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        sample_signal,
    ):
        """Test logging a trade signal without initialized spreadsheet."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = None

        result = logger.log_trade_signal(sample_signal)

        assert result is False

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_log_trade_result(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
        sample_trade,
    ):
        """Test logging a trade result."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Results"] = mock_worksheet

        result = logger.log_trade_result(sample_trade, "TRADE_001")

        assert result is True
        mock_worksheet.append_row.assert_called_once()

        # Check the data that was logged
        logged_data = mock_worksheet.append_row.call_args[0][0]
        assert logged_data[0] == "2024-01-01 12:00:00"  # Entry timestamp
        assert logged_data[1] == "2024-01-01 14:00:00"  # Exit timestamp
        assert logged_data[2] == "BTCUSDT"  # Symbol
        assert logged_data[3] == "BUY"  # Direction
        assert logged_data[4] == 50000.0  # Entry price
        assert logged_data[5] == 52000.0  # Exit price
        assert logged_data[6] == 0.1  # Position size
        assert logged_data[7] == 200.0  # PnL USDT
        assert logged_data[8] == 4.0  # PnL percentage
        assert logged_data[9] == "2:00:00"  # Duration
        assert logged_data[10] == "Take profit hit"  # Exit reason
        assert logged_data[11] == "TRADE_001"  # Trade ID

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_log_daily_summary(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test logging daily summary."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Daily Summary"] = mock_worksheet

        summary_data = {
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
            "notes": "Good trading day",
        }

        result = logger.log_daily_summary(summary_data)

        assert result is True
        mock_worksheet.append_row.assert_called_once()

        # Check the data that was logged
        logged_data = mock_worksheet.append_row.call_args[0][0]
        assert logged_data[0] == "2024-01-01"  # Date
        assert logged_data[1] == 5  # Total signals
        assert logged_data[2] == 3  # Trades executed
        assert logged_data[3] == 2  # Winning trades
        assert logged_data[4] == 1  # Losing trades
        assert logged_data[5] == 150.0  # Total PnL
        assert logged_data[6] == 66.67  # Win rate
        assert logged_data[7] == 200.0  # Largest win
        assert logged_data[8] == -50.0  # Largest loss
        assert logged_data[9] == 0.05  # Max drawdown
        assert logged_data[10] == "Good trading day"  # Notes

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_log_performance_metrics(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test logging performance metrics."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Performance Metrics"] = mock_worksheet

        metrics_data = {
            "date": "2024-01-01",
            "total_trades": 10,
            "win_rate": 70.0,
            "profit_factor": 2.5,
            "average_win": 150.0,
            "average_loss": -60.0,
            "max_drawdown": 0.08,
            "sharpe_ratio": 1.8,
            "total_return": 0.15,
            "account_balance": 11500.0,
        }

        result = logger.log_performance_metrics(metrics_data)

        assert result is True
        mock_worksheet.append_row.assert_called_once()

        # Check the data that was logged
        logged_data = mock_worksheet.append_row.call_args[0][0]
        assert logged_data[0] == "2024-01-01"  # Date
        assert logged_data[1] == 10  # Total trades
        assert logged_data[2] == 70.0  # Win rate
        assert logged_data[3] == 2.5  # Profit factor
        assert logged_data[4] == 150.0  # Average win
        assert logged_data[5] == -60.0  # Average loss
        assert logged_data[6] == 0.08  # Max drawdown
        assert logged_data[7] == 1.8  # Sharpe ratio
        assert logged_data[8] == 0.15  # Total return
        assert logged_data[9] == 11500.0  # Account balance

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_update_signal_status(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test updating signal status."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Signals"] = mock_worksheet

        # Mock existing records
        mock_records = [
            {
                "Timestamp": "2024-01-01 12:00:00",
                "Symbol": "BTCUSDT",
                "Status": "Active",
            },
            {
                "Timestamp": "2024-01-01 13:00:00",
                "Symbol": "ETHUSDT",
                "Status": "Active",
            },
        ]
        mock_worksheet.get_all_records.return_value = mock_records

        signal_timestamp = datetime(2024, 1, 1, 12, 0, 0)
        result = logger.update_signal_status(signal_timestamp, "BTCUSDT", "Executed")

        assert result is True
        mock_worksheet.get_all_records.assert_called_once()
        mock_worksheet.update_cell.assert_called_once_with(2, 12, "Executed")

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_update_signal_status_not_found(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test updating signal status when signal is not found."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Signals"] = mock_worksheet

        # Mock empty records
        mock_worksheet.get_all_records.return_value = []

        signal_timestamp = datetime(2024, 1, 1, 12, 0, 0)
        result = logger.update_signal_status(signal_timestamp, "BTCUSDT", "Executed")

        assert result is False
        mock_worksheet.update_cell.assert_not_called()

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_recent_signals(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test getting recent signals."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Signals"] = mock_worksheet

        # Mock records
        mock_records = [
            {"Timestamp": "2024-01-01 10:00:00", "Symbol": "BTCUSDT"},
            {"Timestamp": "2024-01-01 11:00:00", "Symbol": "ETHUSDT"},
            {"Timestamp": "2024-01-01 12:00:00", "Symbol": "BNBUSDT"},
        ]
        mock_worksheet.get_all_records.return_value = mock_records

        result = logger.get_recent_signals(2)

        assert len(result) == 2
        assert result[0]["Symbol"] == "ETHUSDT"
        assert result[1]["Symbol"] == "BNBUSDT"

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_get_trade_statistics(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
        mock_worksheet,
    ):
        """Test getting trade statistics."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet
        logger.worksheets["Trade Results"] = mock_worksheet

        # Mock recent trade records (use current date to ensure they're within 30 days)
        current_date = datetime.now().strftime("%Y-%m-%d")
        mock_records = [
            {"Entry Timestamp": f"{current_date} 12:00:00", "PnL USDT": "100.0"},
            {"Entry Timestamp": f"{current_date} 13:00:00", "PnL USDT": "-50.0"},
            {"Entry Timestamp": f"{current_date} 14:00:00", "PnL USDT": "200.0"},
        ]
        mock_worksheet.get_all_records.return_value = mock_records

        result = logger.get_trade_statistics(30)

        assert result["total_trades"] == 3
        assert result["winning_trades"] == 2
        assert result["losing_trades"] == 1
        assert result["win_rate"] == pytest.approx(66.67, rel=1e-2)
        assert result["total_pnl"] == 250.0

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_test_connection_success(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
    ):
        """Test successful connection test."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet

        result = logger.test_connection()

        assert result is True
        mock_client.list_permissions.assert_called_once_with(mock_spreadsheet.id)

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_test_connection_failure(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
        mock_spreadsheet,
    ):
        """Test connection test failure."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client
        mock_client.list_permissions.side_effect = Exception("Connection failed")

        logger = TradeLogger(config)
        logger.spreadsheet = mock_spreadsheet

        result = logger.test_connection()

        assert result is False

    @patch("src.services.trade_logger.gspread.authorize")
    @patch("src.services.trade_logger.Credentials.from_service_account_file")
    def test_close(
        self,
        mock_creds_from_file,
        mock_authorize,
        config,
        mock_credentials,
        mock_client,
    ):
        """Test closing the trade logger."""
        mock_creds_from_file.return_value = mock_credentials
        mock_authorize.return_value = mock_client

        logger = TradeLogger(config)
        logger.worksheets["test"] = Mock()

        logger.close()

        assert logger.client is None
        assert logger.spreadsheet is None
        assert len(logger.worksheets) == 0
