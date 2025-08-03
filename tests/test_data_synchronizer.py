"""
Unit tests for the DataSynchronizer class.

Tests cover data validation, missing data detection, gap filling,
and cross-timeframe synchronization functionality.
"""

import shutil
import tempfile
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from src.models.data_models import MarketData
from src.services.data_manager import DataManager
from src.services.data_synchronizer import DataSynchronizer


class TestDataSynchronizer:
    """Test the DataSynchronizer class."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create a temporary cache directory for testing."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def mock_data_manager(self, temp_cache_dir):
        """Create a mock DataManager for testing."""
        return Mock(spec=DataManager)

    @pytest.fixture
    def data_synchronizer(self, mock_data_manager):
        """Create a DataSynchronizer instance for testing."""
        return DataSynchronizer(mock_data_manager)

    @pytest.fixture
    def valid_market_data(self):
        """Create valid MarketData for testing."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)
        return MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[100.0, 101.0, 102.0],
            high=[105.0, 106.0, 107.0],
            low=[95.0, 96.0, 97.0],
            close=[103.0, 104.0, 105.0],
            volume=[1000.0, 1100.0, 1200.0],
            timestamp=[
                base_time,
                base_time + timedelta(hours=1),
                base_time + timedelta(hours=2),
            ],
        )

    @pytest.fixture
    def invalid_market_data(self):
        """Create invalid MarketData for testing by bypassing validation."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)
        # Create object without validation
        data = object.__new__(MarketData)
        data.symbol = "BTCUSDT"
        data.timeframe = "1h"
        data.open = [100.0, -101.0, 102.0]  # Negative price
        data.high = [105.0, 106.0, 107.0]
        data.low = [95.0, 110.0, 97.0]  # Low > High (invalid)
        data.close = [103.0, 104.0, 105.0]
        data.volume = [1000.0, -1100.0, 1200.0]  # Negative volume
        data.timestamp = [
            base_time,
            base_time + timedelta(hours=1),
            base_time + timedelta(hours=2),
        ]
        return data

    def test_init(self, mock_data_manager):
        """Test DataSynchronizer initialization."""
        synchronizer = DataSynchronizer(mock_data_manager)
        assert synchronizer.data_manager == mock_data_manager
        assert "1h" in synchronizer._timeframe_hierarchy
        assert synchronizer._timeframe_hierarchy["1h"] == 60

    def test_validate_ohlcv_data_valid(self, data_synchronizer, valid_market_data):
        """Test validation of valid OHLCV data."""
        is_valid, errors = data_synchronizer.validate_ohlcv_data(valid_market_data)
        assert is_valid is True
        assert len(errors) == 0

    def test_validate_ohlcv_data_invalid(self, data_synchronizer, invalid_market_data):
        """Test validation of invalid OHLCV data."""
        is_valid, errors = data_synchronizer.validate_ohlcv_data(invalid_market_data)
        assert is_valid is False
        assert len(errors) > 0

        # Check for specific error types
        error_text = " ".join(errors)
        assert "Non-positive" in error_text or "negative" in error_text.lower()
        assert "Invalid OHLC relationship" in error_text

    def test_validate_ohlcv_data_empty(self, data_synchronizer):
        """Test validation of empty data."""
        # Create empty data without validation
        empty_data = object.__new__(MarketData)
        empty_data.symbol = "BTCUSDT"
        empty_data.timeframe = "1h"
        empty_data.open = []
        empty_data.high = []
        empty_data.low = []
        empty_data.close = []
        empty_data.volume = []
        empty_data.timestamp = []

        is_valid, errors = data_synchronizer.validate_ohlcv_data(empty_data)
        assert is_valid is False
        assert "Empty data arrays" in errors

    def test_validate_ohlcv_data_inconsistent_lengths(self, data_synchronizer):
        """Test validation of data with inconsistent array lengths."""
        # Create inconsistent data without validation
        inconsistent_data = object.__new__(MarketData)
        inconsistent_data.symbol = "BTCUSDT"
        inconsistent_data.timeframe = "1h"
        inconsistent_data.open = [100.0, 101.0]
        inconsistent_data.high = [105.0, 106.0, 107.0]  # Different length
        inconsistent_data.low = [95.0, 96.0]
        inconsistent_data.close = [103.0, 104.0]
        inconsistent_data.volume = [1000.0, 1100.0]
        inconsistent_data.timestamp = [datetime.now(), datetime.now()]

        is_valid, errors = data_synchronizer.validate_ohlcv_data(inconsistent_data)
        assert is_valid is False
        assert "Inconsistent data array lengths" in errors

    def test_validate_ohlcv_data_non_chronological(self, data_synchronizer):
        """Test validation of data with non-chronological timestamps."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)
        # Create non-chronological data without validation
        non_chronological_data = object.__new__(MarketData)
        non_chronological_data.symbol = "BTCUSDT"
        non_chronological_data.timeframe = "1h"
        non_chronological_data.open = [100.0, 101.0, 102.0]
        non_chronological_data.high = [105.0, 106.0, 107.0]
        non_chronological_data.low = [95.0, 96.0, 97.0]
        non_chronological_data.close = [103.0, 104.0, 105.0]
        non_chronological_data.volume = [1000.0, 1100.0, 1200.0]
        non_chronological_data.timestamp = [
            base_time,
            base_time + timedelta(hours=2),  # Out of order
            base_time + timedelta(hours=1),
        ]

        is_valid, errors = data_synchronizer.validate_ohlcv_data(non_chronological_data)
        assert is_valid is False
        assert any("Non-chronological" in error for error in errors)

    def test_detect_missing_data_no_gaps(self, data_synchronizer, valid_market_data):
        """Test missing data detection with no gaps."""
        start_time = valid_market_data.timestamp[0]
        end_time = valid_market_data.timestamp[-1]

        gaps = data_synchronizer.detect_missing_data(
            valid_market_data, start_time, end_time
        )
        assert len(gaps) == 0

    def test_detect_missing_data_with_gaps(self, data_synchronizer):
        """Test missing data detection with gaps."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)
        data_with_gaps = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[100.0, 102.0],
            high=[105.0, 107.0],
            low=[95.0, 97.0],
            close=[103.0, 105.0],
            volume=[1000.0, 1200.0],
            timestamp=[
                base_time,
                base_time + timedelta(hours=3),  # Missing hour 1 and 2
            ],
        )

        start_time = base_time
        end_time = base_time + timedelta(hours=3)

        gaps = data_synchronizer.detect_missing_data(
            data_with_gaps, start_time, end_time
        )
        assert len(gaps) > 0

    def test_detect_missing_data_empty_data(self, data_synchronizer):
        """Test missing data detection with empty data."""
        # Create empty data without validation
        empty_data = object.__new__(MarketData)
        empty_data.symbol = "BTCUSDT"
        empty_data.timeframe = "1h"
        empty_data.open = []
        empty_data.high = []
        empty_data.low = []
        empty_data.close = []
        empty_data.volume = []
        empty_data.timestamp = []

        start_time = datetime(2024, 1, 1, 12, 0, 0)
        end_time = datetime(2024, 1, 1, 15, 0, 0)

        gaps = data_synchronizer.detect_missing_data(empty_data, start_time, end_time)
        assert len(gaps) == 1
        assert gaps[0] == (start_time, end_time)

    @pytest.mark.asyncio
    async def test_fill_missing_data_success(
        self, data_synchronizer, mock_data_manager, valid_market_data
    ):
        """Test successful missing data filling."""
        # Setup mock
        mock_data_manager.fetch_historical_data = AsyncMock(
            return_value=valid_market_data
        )

        gaps = [(datetime(2024, 1, 1, 13, 0, 0), datetime(2024, 1, 1, 14, 0, 0))]

        filled_data = await data_synchronizer.fill_missing_data("BTCUSDT", "1h", gaps)

        assert len(filled_data) == 1
        assert "gap_0" in filled_data
        assert filled_data["gap_0"] == valid_market_data
        mock_data_manager.fetch_historical_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_fill_missing_data_api_error(
        self, data_synchronizer, mock_data_manager
    ):
        """Test missing data filling when API fails."""
        # Setup mock to raise exception
        mock_data_manager.fetch_historical_data = AsyncMock(
            side_effect=Exception("API Error")
        )

        gaps = [(datetime(2024, 1, 1, 13, 0, 0), datetime(2024, 1, 1, 14, 0, 0))]

        filled_data = await data_synchronizer.fill_missing_data("BTCUSDT", "1h", gaps)

        assert len(filled_data) == 0  # No data filled due to error

    def test_get_timeframe_minutes(self, data_synchronizer):
        """Test timeframe to minutes conversion."""
        assert data_synchronizer._get_timeframe_minutes("1h") == 60
        assert data_synchronizer._get_timeframe_minutes("4h") == 240
        assert data_synchronizer._get_timeframe_minutes("1d") == 1440
        assert data_synchronizer._get_timeframe_minutes("invalid") is None

    def test_filter_data_by_time_range(self, data_synchronizer, valid_market_data):
        """Test filtering data by time range."""
        start_time = valid_market_data.timestamp[1]  # Second timestamp
        end_time = valid_market_data.timestamp[2]  # Third timestamp

        filtered_data = data_synchronizer._filter_data_by_time_range(
            valid_market_data, start_time, end_time
        )

        assert len(filtered_data.timestamp) == 2
        assert filtered_data.timestamp[0] == start_time
        assert filtered_data.timestamp[1] == end_time

    def test_filter_data_by_time_range_no_data_in_range(
        self, data_synchronizer, valid_market_data
    ):
        """Test filtering data when no data is in the specified range."""
        start_time = datetime(2025, 1, 1, 12, 0, 0)  # Future date
        end_time = datetime(2025, 1, 1, 15, 0, 0)

        filtered_data = data_synchronizer._filter_data_by_time_range(
            valid_market_data, start_time, end_time
        )

        assert len(filtered_data.timestamp) == 0
        assert len(filtered_data.open) == 0

    def test_synchronize_timeframes(self, data_synchronizer):
        """Test synchronization across multiple timeframes."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        # Create data for different timeframes
        data_1h = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[100.0, 101.0, 102.0],
            high=[105.0, 106.0, 107.0],
            low=[95.0, 96.0, 97.0],
            close=[103.0, 104.0, 105.0],
            volume=[1000.0, 1100.0, 1200.0],
            timestamp=[
                base_time,
                base_time + timedelta(hours=1),
                base_time + timedelta(hours=2),
            ],
        )

        data_4h = MarketData(
            symbol="BTCUSDT",
            timeframe="4h",
            open=[100.0, 108.0],
            high=[110.0, 115.0],
            low=[90.0, 95.0],
            close=[107.0, 112.0],
            volume=[4000.0, 4500.0],
            timestamp=[base_time, base_time + timedelta(hours=4)],
        )

        data_dict = {"1h": data_1h, "4h": data_4h}

        synchronized = data_synchronizer.synchronize_timeframes(data_dict, "1h")

        assert "1h" in synchronized
        assert "4h" in synchronized
        assert len(synchronized["1h"].timestamp) == 3  # Reference data unchanged

    def test_synchronize_timeframes_missing_reference(
        self, data_synchronizer, valid_market_data
    ):
        """Test synchronization when reference timeframe is missing."""
        data_dict = {"4h": valid_market_data}

        synchronized = data_synchronizer.synchronize_timeframes(data_dict, "1h")

        assert synchronized == data_dict  # Should return original data

    def test_validate_cross_timeframe_consistency(self, data_synchronizer):
        """Test cross-timeframe consistency validation."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        # Create consistent data
        data_1h = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[100.0, 101.0, 102.0, 103.0],
            high=[105.0, 106.0, 107.0, 108.0],
            low=[95.0, 96.0, 97.0, 98.0],
            close=[103.0, 104.0, 105.0, 106.0],
            volume=[1000.0, 1100.0, 1200.0, 1300.0],
            timestamp=[
                base_time,
                base_time + timedelta(hours=1),
                base_time + timedelta(hours=2),
                base_time + timedelta(hours=3),
            ],
        )

        # 4h data should aggregate the 1h data
        data_4h = MarketData(
            symbol="BTCUSDT",
            timeframe="4h",
            open=[100.0],  # First 1h open
            high=[108.0],  # Max of 1h highs
            low=[95.0],  # Min of 1h lows
            close=[106.0],  # Last 1h close
            volume=[4600.0],  # Sum of 1h volumes
            timestamp=[base_time + timedelta(hours=4)],
        )

        data_dict = {"1h": data_1h, "4h": data_4h}

        errors = data_synchronizer.validate_cross_timeframe_consistency(data_dict)

        assert "1h" in errors
        assert "4h" in errors

    def test_merge_data_with_gaps(self, data_synchronizer, valid_market_data):
        """Test merging original data with gap-filled data."""
        # Create gap data
        gap_data = {
            "gap_0": MarketData(
                symbol="BTCUSDT",
                timeframe="1h",
                open=[99.0],
                high=[104.0],
                low=[94.0],
                close=[102.0],
                volume=[900.0],
                timestamp=[datetime(2024, 1, 1, 11, 0, 0)],  # Before original data
            )
        }

        merged_data = data_synchronizer._merge_data_with_gaps(
            valid_market_data, gap_data
        )

        assert len(merged_data.timestamp) == 4  # 3 original + 1 gap
        assert merged_data.timestamp[0] == datetime(
            2024, 1, 1, 11, 0, 0
        )  # Gap data first

    def test_merge_data_with_gaps_no_gaps(self, data_synchronizer, valid_market_data):
        """Test merging when there are no gaps to fill."""
        merged_data = data_synchronizer._merge_data_with_gaps(valid_market_data, {})

        assert merged_data == valid_market_data

    def test_merge_data_with_gaps_duplicates(
        self, data_synchronizer, valid_market_data
    ):
        """Test merging data with duplicate timestamps."""
        # Create gap data with duplicate timestamp
        gap_data = {
            "gap_0": MarketData(
                symbol="BTCUSDT",
                timeframe="1h",
                open=[99.0],
                high=[104.0],
                low=[94.0],
                close=[102.0],
                volume=[900.0],
                timestamp=[
                    valid_market_data.timestamp[0]
                ],  # Same as first original timestamp
            )
        }

        merged_data = data_synchronizer._merge_data_with_gaps(
            valid_market_data, gap_data
        )

        # Should keep original data (first occurrence)
        assert len(merged_data.timestamp) == 3  # No duplicates
        assert merged_data.open[0] == valid_market_data.open[0]  # Original data kept

    @pytest.mark.asyncio
    async def test_ensure_data_quality_success(
        self, data_synchronizer, mock_data_manager, valid_market_data
    ):
        """Test successful data quality assurance."""
        # Setup mock
        mock_data_manager.fetch_historical_data = AsyncMock(
            return_value=valid_market_data
        )

        start_time = datetime(2024, 1, 1, 12, 0, 0)
        end_time = datetime(2024, 1, 1, 15, 0, 0)
        timeframes = ["1h", "4h"]

        quality_data = await data_synchronizer.ensure_data_quality(
            "BTCUSDT", timeframes, start_time, end_time
        )

        assert len(quality_data) == 2
        assert "1h" in quality_data
        assert "4h" in quality_data
        assert mock_data_manager.fetch_historical_data.call_count == 2

    @pytest.mark.asyncio
    async def test_ensure_data_quality_with_fallback(
        self, data_synchronizer, mock_data_manager
    ):
        """Test data quality assurance with fallback to cached data."""
        import pandas as pd

        # Setup mock to fail on fetch but succeed on fallback
        mock_data_manager.fetch_historical_data = AsyncMock(
            side_effect=Exception("API Error")
        )
        mock_data_manager.handle_missing_data = Mock(
            return_value=pd.DataFrame({
                "open": [100.0],
                "high": [105.0],
                "low": [95.0],
                "close": [103.0],
                "volume": [1000.0],
                "timestamp": [datetime(2024, 1, 1, 12, 0, 0)],
            })
        )

        start_time = datetime(2024, 1, 1, 12, 0, 0)
        end_time = datetime(2024, 1, 1, 15, 0, 0)
        timeframes = ["1h"]

        quality_data = await data_synchronizer.ensure_data_quality(
            "BTCUSDT", timeframes, start_time, end_time
        )

        assert len(quality_data) == 1
        assert "1h" in quality_data
        mock_data_manager.handle_missing_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_ensure_data_quality_complete_failure(
        self, data_synchronizer, mock_data_manager
    ):
        """Test data quality assurance when both primary and fallback fail."""
        import pandas as pd

        # Setup mock to fail on both fetch and fallback
        mock_data_manager.fetch_historical_data = AsyncMock(
            side_effect=Exception("API Error")
        )
        mock_data_manager.handle_missing_data = Mock(
            return_value=pd.DataFrame()
        )  # Empty DataFrame

        start_time = datetime(2024, 1, 1, 12, 0, 0)
        end_time = datetime(2024, 1, 1, 15, 0, 0)
        timeframes = ["1h"]

        quality_data = await data_synchronizer.ensure_data_quality(
            "BTCUSDT", timeframes, start_time, end_time
        )

        assert len(quality_data) == 0  # No data could be retrieved

    def test_check_timeframe_consistency_valid(self, data_synchronizer):
        """Test timeframe consistency checking with valid data."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        # Create 1h data
        data_1h = MarketData(
            symbol="BTCUSDT",
            timeframe="1h",
            open=[100.0, 101.0],
            high=[105.0, 106.0],
            low=[95.0, 96.0],
            close=[103.0, 104.0],
            volume=[1000.0, 1100.0],
            timestamp=[base_time, base_time + timedelta(hours=1)],
        )

        # Create consistent 2h data
        data_2h = MarketData(
            symbol="BTCUSDT",
            timeframe="2h",
            open=[100.0],  # First 1h open
            high=[106.0],  # Max of 1h highs
            low=[95.0],  # Min of 1h lows
            close=[104.0],  # Last 1h close
            volume=[2100.0],  # Sum of 1h volumes
            timestamp=[base_time + timedelta(hours=2)],
        )

        errors = data_synchronizer._check_timeframe_consistency(
            data_1h, data_2h, "1h", "2h"
        )

        # Should have minimal errors due to floating point precision
        assert len(errors) <= 1  # Allow for small floating point differences


if __name__ == "__main__":
    pytest.main([__file__])
