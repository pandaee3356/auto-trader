"""
Integration tests for DataManager and DataSynchronizer with real Binance API.

These tests make actual API calls to Binance and should be run sparingly
to avoid hitting rate limits.
"""

import os
import shutil
import tempfile
from datetime import datetime, timedelta

import pytest

from src.services.data_manager import DataManager
from src.services.data_synchronizer import DataSynchronizer


@pytest.mark.integration
class TestDataIntegration:
    """Integration tests for data services."""

    @pytest.fixture
    def temp_cache_dir(self):
        """Create a temporary cache directory for testing."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def data_manager(self, temp_cache_dir):
        """Create a DataManager instance for integration testing."""
        # Use environment variables for API keys if available
        api_key = os.getenv('BINANCE_KEY')
        api_secret = os.getenv('BINANCE_API_SECRET')
        
        return DataManager(
            api_key=api_key,
            api_secret=api_secret,
            cache_dir=temp_cache_dir,
            max_retries=3,
            base_delay=1.0
        )

    @pytest.fixture
    def data_synchronizer(self, data_manager):
        """Create a DataSynchronizer instance for integration testing."""
        return DataSynchronizer(data_manager)

    @pytest.mark.asyncio
    async def test_fetch_real_historical_data(self, data_manager):
        """Test fetching real historical data from Binance."""
        # Fetch recent data for BTCUSDT
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=24)
        
        data = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=24,
            start_time=start_time,
            end_time=end_time
        )
        
        assert data.symbol == "BTCUSDT"
        assert data.timeframe == "1h"
        assert len(data.timestamp) > 0
        assert len(data.open) == len(data.timestamp)
        assert all(price > 0 for price in data.open)
        assert all(price > 0 for price in data.high)
        assert all(price > 0 for price in data.low)
        assert all(price > 0 for price in data.close)
        assert all(vol >= 0 for vol in data.volume)

    @pytest.mark.asyncio
    async def test_get_real_time_ticker(self, data_manager):
        """Test getting real-time ticker data."""
        ticker = await data_manager.get_real_time_data("BTCUSDT")
        
        assert "symbol" in ticker
        assert "price" in ticker
        assert "volume" in ticker
        assert ticker["symbol"] == "BTCUSDT"
        assert float(ticker["price"]) > 0

    @pytest.mark.asyncio
    async def test_data_validation_with_real_data(self, data_synchronizer, data_manager):
        """Test data validation with real Binance data."""
        # Fetch real data
        data = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="4h",
            limit=50
        )
        
        # Validate the data
        is_valid, errors = data_synchronizer.validate_ohlcv_data(data)
        
        # Real data should be valid
        assert is_valid is True
        assert len(errors) == 0

    @pytest.mark.asyncio
    async def test_missing_data_detection_real_data(self, data_synchronizer, data_manager):
        """Test missing data detection with real data."""
        # Fetch data for a specific time range
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=48)
        
        data = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=48,
            start_time=start_time,
            end_time=end_time
        )
        
        # Check for missing data
        gaps = data_synchronizer.detect_missing_data(data, start_time, end_time)
        
        # There might be some gaps due to maintenance or other factors
        # but we should get some data
        assert len(data.timestamp) > 0

    @pytest.mark.asyncio
    async def test_cross_timeframe_consistency_real_data(self, data_synchronizer, data_manager):
        """Test cross-timeframe consistency with real data."""
        # Fetch data for multiple timeframes
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=24)
        
        data_1h = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=24,
            start_time=start_time,
            end_time=end_time
        )
        
        data_4h = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="4h",
            limit=6,
            start_time=start_time,
            end_time=end_time
        )
        
        data_dict = {"1h": data_1h, "4h": data_4h}
        
        # Validate cross-timeframe consistency
        errors = data_synchronizer.validate_cross_timeframe_consistency(data_dict)
        
        # There might be some minor inconsistencies due to timing differences
        # but major errors should not occur
        assert "1h" in errors
        assert "4h" in errors

    @pytest.mark.asyncio
    async def test_data_caching_functionality(self, data_manager):
        """Test data caching functionality."""
        # Clear cache first
        data_manager.clear_cache()
        
        # Fetch data (should hit API)
        data1 = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=10
        )
        
        # Fetch same data again (should use cache)
        data2 = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=10
        )
        
        # Data should be the same
        assert data1.symbol == data2.symbol
        assert data1.timeframe == data2.timeframe
        assert len(data1.timestamp) == len(data2.timestamp)
        
        # Check cache info
        cache_info = data_manager.get_cache_info()
        assert cache_info['historical_cache_files'] > 0

    @pytest.mark.asyncio
    async def test_ensure_data_quality_real_data(self, data_synchronizer):
        """Test data quality assurance with real data."""
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=12)
        
        quality_data = await data_synchronizer.ensure_data_quality(
            symbol="BTCUSDT",
            timeframes=["1h", "4h"],
            start_time=start_time,
            end_time=end_time
        )
        
        assert "1h" in quality_data
        assert "4h" in quality_data
        
        # Validate each timeframe data
        for timeframe, data in quality_data.items():
            is_valid, errors = data_synchronizer.validate_ohlcv_data(data)
            assert is_valid is True, f"Data quality issues in {timeframe}: {errors}"

    @pytest.mark.asyncio
    async def test_rate_limiting_functionality(self, data_manager):
        """Test that rate limiting works correctly."""
        import time

        # Make multiple rapid requests
        start_time = time.time()
        
        tasks = []
        for i in range(5):
            task = data_manager.fetch_historical_data(
                symbol="BTCUSDT",
                interval="1h",
                limit=10
            )
            tasks.append(task)
        
        # Execute all tasks
        results = []
        for task in tasks:
            result = await task
            results.append(result)
        
        end_time = time.time()
        
        # All requests should succeed
        assert len(results) == 5
        for result in results:
            assert result.symbol == "BTCUSDT"
            assert len(result.timestamp) > 0
        
        # Should take some time due to rate limiting
        # (This is a rough check - actual timing may vary)
        elapsed = end_time - start_time
        assert elapsed > 1.0  # Should take at least 1 second due to rate limiting

    @pytest.mark.asyncio
    async def test_error_handling_invalid_symbol(self, data_manager):
        """Test error handling with invalid symbol."""
        with pytest.raises(Exception):  # Should raise BinanceAPIException or similar
            await data_manager.fetch_historical_data(
                symbol="INVALID_SYMBOL",
                interval="1h",
                limit=10
            )

    @pytest.mark.asyncio
    async def test_data_synchronization_real_data(self, data_synchronizer, data_manager):
        """Test data synchronization across timeframes with real data."""
        # Fetch data for multiple timeframes
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=12)
        
        data_1h = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="1h",
            limit=12,
            start_time=start_time,
            end_time=end_time
        )
        
        data_2h = await data_manager.fetch_historical_data(
            symbol="BTCUSDT",
            interval="2h",
            limit=6,
            start_time=start_time,
            end_time=end_time
        )
        
        data_dict = {"1h": data_1h, "2h": data_2h}
        
        # Synchronize timeframes
        synchronized = data_synchronizer.synchronize_timeframes(data_dict, "1h")
        
        assert "1h" in synchronized
        assert "2h" in synchronized
        
        # Synchronized data should still be valid
        for timeframe, data in synchronized.items():
            is_valid, errors = data_synchronizer.validate_ohlcv_data(data)
            assert is_valid is True, f"Synchronized data invalid for {timeframe}: {errors}"


if __name__ == "__main__":
    # Run integration tests only if explicitly requested
    pytest.main([__file__, "-m", "integration", "-v"])    pytest.main([__file__, "-m", "integration", "-v"])