"""
Unit tests for the DataManager class.

Tests cover all functionality including API integration, rate limiting,
error handling, caching, and data validation.
"""

import json
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import pytest
from binance.exceptions import BinanceAPIException, BinanceRequestException

from src.models.data_models import MarketData
from src.services.data_manager import DataManager, RateLimiter


class TestRateLimiter:
    """Test the RateLimiter class."""

    @pytest.mark.asyncio
    async def test_rate_limiter_allows_requests_under_limit(self):
        """Test that rate limiter allows requests under the limit."""
        limiter = RateLimiter(max_requests_per_minute=5)

        # Should allow 5 requests without delay
        for _ in range(5):
            await limiter.acquire()

        assert len(limiter.requests) == 5

    @pytest.mark.asyncio
    async def test_rate_limiter_blocks_requests_over_limit(self):
        """Test that rate limiter blocks requests over the limit."""
        # Use a very short time window for testing
        limiter = RateLimiter(max_requests_per_minute=2)

        # Mock time to control the test
        with patch("time.time") as mock_time:
            # Set initial time
            mock_time.return_value = 1000.0

            # Fill up the limit
            await limiter.acquire()
            await limiter.acquire()

            # Advance time slightly but not enough to clear the window
            mock_time.return_value = 1010.0  # 10 seconds later

            # Mock sleep to avoid actual waiting
            with patch("asyncio.sleep") as mock_sleep:
                mock_sleep.return_value = None
                await limiter.acquire()

                # Should have called sleep with some positive value
                mock_sleep.assert_called_once()
                sleep_time = mock_sleep.call_args[0][0]
                assert sleep_time > 0


class TestDataManager:
    """Test the DataManager class."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create a temporary cache directory for testing."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def data_manager(self, temp_cache_dir):
        """Create a DataManager instance for testing."""
        return DataManager(
            api_key="test_key",
            api_secret="test_secret",
            cache_dir=temp_cache_dir,
            max_retries=2,
            base_delay=0.1,
        )

    @pytest.fixture
    def sample_klines_data(self):
        """Sample klines data from Binance API."""
        return [
            [
                1640995200000,
                "47000.00",
                "47500.00",
                "46500.00",
                "47200.00",
                "100.5",
                1640998800000,
                "4720000.00",
                1000,
                "50.25",
                "2360000.00",
                "0",
            ],
            [
                1640998800000,
                "47200.00",
                "47800.00",
                "46800.00",
                "47600.00",
                "120.3",
                1641002400000,
                "5723200.00",
                1200,
                "60.15",
                "2861600.00",
                "0",
            ],
            [
                1641002400000,
                "47600.00",
                "48000.00",
                "47300.00",
                "47800.00",
                "95.7",
                1641006000000,
                "4571600.00",
                950,
                "47.85",
                "2285800.00",
                "0",
            ],
        ]

    @pytest.fixture
    def sample_ticker_data(self):
        """Sample ticker data from Binance API."""
        return {
            "symbol": "BTCUSDT",
            "price": "47500.00",
            "priceChange": "500.00",
            "priceChangePercent": "1.06",
            "weightedAvgPrice": "47250.00",
            "prevClosePrice": "47000.00",
            "lastPrice": "47500.00",
            "lastQty": "0.1",
            "bidPrice": "47499.00",
            "askPrice": "47501.00",
            "openPrice": "47000.00",
            "highPrice": "48000.00",
            "lowPrice": "46500.00",
            "volume": "1000.5",
            "quoteVolume": "47250000.00",
            "openTime": 1640995200000,
            "closeTime": 1641081600000,
            "firstId": 1000000,
            "lastId": 1001000,
            "count": 1000,
        }

    def test_init(self, temp_cache_dir):
        """Test DataManager initialization."""
        dm = DataManager(
            api_key="test_key", api_secret="test_secret", cache_dir=temp_cache_dir
        )

        assert dm.cache_dir == Path(temp_cache_dir)
        assert dm.cache_dir.exists()
        assert dm.max_retries == 3
        assert dm.base_delay == 1.0
        assert isinstance(dm.rate_limiter, RateLimiter)

    @pytest.mark.asyncio
    async def test_fetch_historical_data_success(
        self, data_manager, sample_klines_data
    ):
        """Test successful historical data fetching."""
        with patch.object(
            data_manager.client,
            "get_historical_klines",
            return_value=sample_klines_data,
        ):
            result = await data_manager.fetch_historical_data("BTCUSDT", "1h", 100)

            assert isinstance(result, MarketData)
            assert result.symbol == "BTCUSDT"
            assert result.timeframe == "1h"
            assert len(result.open) == 3
            assert len(result.high) == 3
            assert len(result.low) == 3
            assert len(result.close) == 3
            assert len(result.volume) == 3
            assert len(result.timestamp) == 3

    @pytest.mark.asyncio
    async def test_fetch_historical_data_invalid_params(self, data_manager):
        """Test fetch_historical_data with invalid parameters."""
        # Test empty symbol
        with pytest.raises(ValueError, match="Symbol must be a non-empty string"):
            await data_manager.fetch_historical_data("", "1h", 100)

        # Test empty interval
        with pytest.raises(ValueError, match="Interval must be a non-empty string"):
            await data_manager.fetch_historical_data("BTCUSDT", "", 100)

        # Test invalid limit
        with pytest.raises(ValueError, match="Limit must be between 1 and 1000"):
            await data_manager.fetch_historical_data("BTCUSDT", "1h", 0)

        with pytest.raises(ValueError, match="Limit must be between 1 and 1000"):
            await data_manager.fetch_historical_data("BTCUSDT", "1h", 1001)

    @pytest.mark.asyncio
    async def test_fetch_historical_data_no_data(self, data_manager):
        """Test fetch_historical_data when no data is returned."""
        with patch.object(
            data_manager.client, "get_historical_klines", return_value=[]
        ):
            with pytest.raises(ValueError, match="No data returned for BTCUSDT 1h"):
                await data_manager.fetch_historical_data("BTCUSDT", "1h", 100)

    @pytest.mark.asyncio
    async def test_get_real_time_data_success(self, data_manager, sample_ticker_data):
        """Test successful real-time data fetching."""
        with patch.object(
            data_manager.client, "get_ticker", return_value=sample_ticker_data
        ):
            result = await data_manager.get_real_time_data("BTCUSDT")

            assert result == sample_ticker_data
            assert result["symbol"] == "BTCUSDT"
            assert result["price"] == "47500.00"

    @pytest.mark.asyncio
    async def test_get_real_time_data_invalid_symbol(self, data_manager):
        """Test get_real_time_data with invalid symbol."""
        with pytest.raises(ValueError, match="Symbol must be a non-empty string"):
            await data_manager.get_real_time_data("")

    @pytest.mark.asyncio
    async def test_get_real_time_data_caching(self, data_manager, sample_ticker_data):
        """Test real-time data caching."""
        with patch.object(
            data_manager.client, "get_ticker", return_value=sample_ticker_data
        ) as mock_get_ticker:
            # First call should hit the API
            result1 = await data_manager.get_real_time_data("BTCUSDT")
            assert mock_get_ticker.call_count == 1

            # Second call should use cache
            result2 = await data_manager.get_real_time_data("BTCUSDT")
            assert mock_get_ticker.call_count == 1  # No additional API call
            assert result1 == result2

    @pytest.mark.asyncio
    async def test_api_request_retry_logic(self, data_manager):
        """Test API request retry logic with exponential backoff."""
        mock_func = Mock(
            side_effect=[
                BinanceRequestException("Network error"),
                {"success": True},
            ]
        )

        # Mock asyncio.sleep in the data_manager module to avoid actual delays
        with patch("src.services.data_manager.asyncio.sleep") as mock_sleep:
            mock_sleep.return_value = None
            result = await data_manager._make_api_request(mock_func)

        assert result == {"success": True}
        assert mock_func.call_count == 2  # 1 failure + 1 success

    @pytest.mark.asyncio
    async def test_api_request_max_retries_exceeded(self, data_manager):
        """Test API request when max retries are exceeded."""
        mock_func = Mock(side_effect=BinanceRequestException("Persistent error"))

        with pytest.raises(BinanceRequestException):
            await data_manager._make_api_request(mock_func)

        assert mock_func.call_count == data_manager.max_retries

    @pytest.mark.asyncio
    async def test_api_request_binance_api_exception(self, data_manager):
        """Test API request with BinanceAPIException (no retry)."""
        # Create a mock response object for BinanceAPIException
        mock_response = Mock()
        mock_response.text = '{"code": -1121, "msg": "Invalid symbol."}'

        mock_func = Mock(
            side_effect=BinanceAPIException(mock_response, 400, mock_response.text)
        )

        with pytest.raises(BinanceAPIException):
            await data_manager._make_api_request(mock_func)

        assert mock_func.call_count == 1  # No retry for API exceptions

    def test_validate_data_integrity_valid_data(self, data_manager):
        """Test data integrity validation with valid data."""
        data = pd.DataFrame({
            "open": [100.0, 101.0, 102.0],
            "high": [105.0, 106.0, 107.0],
            "low": [95.0, 96.0, 97.0],
            "close": [103.0, 104.0, 105.0],
            "volume": [1000.0, 1100.0, 1200.0],
        })

        assert data_manager.validate_data_integrity(data) is True

    def test_validate_data_integrity_empty_data(self, data_manager):
        """Test data integrity validation with empty data."""
        data = pd.DataFrame()
        assert data_manager.validate_data_integrity(data) is False

    def test_validate_data_integrity_missing_columns(self, data_manager):
        """Test data integrity validation with missing columns."""
        data = pd.DataFrame({
            "open": [100.0, 101.0],
            "high": [105.0, 106.0],
            # Missing 'low', 'close', 'volume'
        })

        assert data_manager.validate_data_integrity(data) is False

    def test_validate_data_integrity_negative_prices(self, data_manager):
        """Test data integrity validation with negative prices."""
        data = pd.DataFrame({
            "open": [100.0, -101.0],  # Negative price
            "high": [105.0, 106.0],
            "low": [95.0, 96.0],
            "close": [103.0, 104.0],
            "volume": [1000.0, 1100.0],
        })

        assert data_manager.validate_data_integrity(data) is False

    def test_validate_data_integrity_invalid_ohlc(self, data_manager):
        """Test data integrity validation with invalid OHLC relationships."""
        data = pd.DataFrame({
            "open": [100.0, 101.0],
            "high": [95.0, 106.0],  # High < Open (invalid)
            "low": [95.0, 96.0],
            "close": [103.0, 104.0],
            "volume": [1000.0, 1100.0],
        })

        assert data_manager.validate_data_integrity(data) is False

    def test_validate_data_integrity_negative_volume(self, data_manager):
        """Test data integrity validation with negative volume."""
        data = pd.DataFrame({
            "open": [100.0, 101.0],
            "high": [105.0, 106.0],
            "low": [95.0, 96.0],
            "close": [103.0, 104.0],
            "volume": [1000.0, -1100.0],  # Negative volume
        })

        assert data_manager.validate_data_integrity(data) is False

    def test_validate_data_integrity_nan_values(self, data_manager):
        """Test data integrity validation with NaN values."""
        data = pd.DataFrame({
            "open": [100.0, None],  # NaN value
            "high": [105.0, 106.0],
            "low": [95.0, 96.0],
            "close": [103.0, 104.0],
            "volume": [1000.0, 1100.0],
        })

        assert data_manager.validate_data_integrity(data) is False

    def test_convert_klines_to_market_data(self, data_manager, sample_klines_data):
        """Test conversion of klines data to MarketData object."""
        result = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )

        assert isinstance(result, MarketData)
        assert result.symbol == "BTCUSDT"
        assert result.timeframe == "1h"
        assert len(result.open) == 3
        assert result.open[0] == 47000.0
        assert result.high[0] == 47500.0
        assert result.low[0] == 46500.0
        assert result.close[0] == 47200.0
        assert result.volume[0] == 100.5

    def test_cache_filename_generation(self, data_manager):
        """Test cache filename generation."""
        filename = data_manager._get_cache_filename("BTCUSDT", "1h")
        expected = data_manager.cache_dir / "BTCUSDT_1h_cache.json"
        assert filename == expected

    def test_cache_historical_data(self, data_manager, sample_klines_data):
        """Test caching of historical data."""
        market_data = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )

        data_manager._cache_historical_data(market_data, 100)

        cache_file = data_manager._get_cache_filename("BTCUSDT", "1h")
        assert cache_file.exists()

        with open(cache_file, "r") as f:
            cached_data = json.load(f)

        assert cached_data["symbol"] == "BTCUSDT"
        assert cached_data["timeframe"] == "1h"
        assert len(cached_data["open"]) == 3

    def test_get_cached_historical_data(self, data_manager, sample_klines_data):
        """Test retrieval of cached historical data."""
        # First cache some data
        market_data = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )
        data_manager._cache_historical_data(market_data, 100)

        # Then retrieve it
        cached_data = data_manager._get_cached_historical_data("BTCUSDT", "1h", 100)

        assert cached_data is not None
        assert cached_data.symbol == "BTCUSDT"
        assert cached_data.timeframe == "1h"
        assert len(cached_data.open) == 3

    def test_get_cached_historical_data_expired(self, data_manager, sample_klines_data):
        """Test retrieval of expired cached data."""
        # Create cache data with old timestamp
        cache_file = data_manager._get_cache_filename("BTCUSDT", "1h")
        old_timestamp = datetime.now() - timedelta(hours=2)

        cache_data = {
            "symbol": "BTCUSDT",
            "timeframe": "1h",
            "open": [47000.0],
            "high": [47500.0],
            "low": [46500.0],
            "close": [47200.0],
            "volume": [100.5],
            "timestamps": [datetime.now().isoformat()],
            "timestamp": old_timestamp.isoformat(),
            "limit": 100,
        }

        with open(cache_file, "w") as f:
            json.dump(cache_data, f)

        # Should return None for expired cache
        cached_data = data_manager._get_cached_historical_data("BTCUSDT", "1h", 100)
        assert cached_data is None

    def test_clear_cache(self, data_manager, sample_klines_data):
        """Test clearing all cached data."""
        # Cache some data
        market_data = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )
        data_manager._cache_historical_data(market_data, 100)
        data_manager._real_time_cache["BTCUSDT"] = {"price": "47500.00"}
        data_manager._cache_timestamps["BTCUSDT"] = datetime.now()

        # Verify cache exists
        cache_file = data_manager._get_cache_filename("BTCUSDT", "1h")
        assert cache_file.exists()
        assert len(data_manager._real_time_cache) > 0

        # Clear cache
        data_manager.clear_cache()

        # Verify cache is cleared
        assert not cache_file.exists()
        assert len(data_manager._real_time_cache) == 0
        assert len(data_manager._cache_timestamps) == 0

    def test_get_cache_info(self, data_manager, sample_klines_data):
        """Test getting cache information."""
        # Cache some data
        market_data = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )
        data_manager._cache_historical_data(market_data, 100)
        data_manager._real_time_cache["BTCUSDT"] = {"price": "47500.00"}

        info = data_manager.get_cache_info()

        assert "cache_directory" in info
        assert "historical_cache_files" in info
        assert "real_time_cache_entries" in info
        assert "cache_files" in info
        assert info["historical_cache_files"] == 1
        assert info["real_time_cache_entries"] == 1

    @pytest.mark.asyncio
    async def test_update_data_cache(self, data_manager, sample_klines_data):
        """Test updating data cache."""
        with patch.object(
            data_manager.client,
            "get_historical_klines",
            return_value=sample_klines_data,
        ):
            await data_manager.update_data_cache("BTCUSDT", "1h")

            # Verify cache was created
            cache_file = data_manager._get_cache_filename("BTCUSDT", "1h")
            assert cache_file.exists()

    def test_handle_missing_data_with_cache(self, data_manager, sample_klines_data):
        """Test handling missing data when cache is available."""
        # Cache some data first
        market_data = data_manager._convert_klines_to_market_data(
            sample_klines_data, "BTCUSDT", "1h"
        )
        data_manager._cache_historical_data(market_data, 100)

        # Handle missing data
        result = data_manager.handle_missing_data("BTCUSDT", "1h")

        assert not result.empty
        assert len(result) == 3

    def test_handle_missing_data_no_cache(self, data_manager):
        """Test handling missing data when no cache is available."""
        with patch.object(
            data_manager, "fetch_historical_data", side_effect=Exception("API error")
        ):
            result = data_manager.handle_missing_data("BTCUSDT", "1h")

            assert result.empty

    def test_real_time_cache_ttl(self, data_manager):
        """Test real-time cache TTL functionality."""
        symbol = "BTCUSDT"

        # Add data to cache
        data_manager._real_time_cache[symbol] = {"price": "47500.00"}
        data_manager._cache_timestamps[symbol] = datetime.now() - timedelta(
            seconds=31
        )  # Expired

        assert not data_manager._is_real_time_cache_valid(symbol)

        # Update timestamp to be recent
        data_manager._cache_timestamps[symbol] = datetime.now()
        assert data_manager._is_real_time_cache_valid(symbol)


if __name__ == "__main__":
    pytest.main([__file__])
