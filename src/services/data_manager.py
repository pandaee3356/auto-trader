"""
Data Manager for Binance API integration.

This module provides the DataManager class that handles all market data operations
including fetching historical and real-time data from Binance, implementing rate
limiting, error handling, and data caching.
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException

from ..models.data_models import MarketData

logger = logging.getLogger(__name__)


class RateLimiter:
    """Rate limiter with exponential backoff for API requests."""

    def __init__(self, max_requests_per_minute: int = 1200):
        self.max_requests_per_minute = max_requests_per_minute
        self.requests = []
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Acquire permission to make an API request."""
        async with self.lock:
            now = time.time()
            # Remove requests older than 1 minute
            self.requests = [
                req_time for req_time in self.requests if now - req_time < 60
            ]

            if len(self.requests) >= self.max_requests_per_minute:
                # Calculate wait time
                oldest_request = min(self.requests)
                wait_time = 60 - (now - oldest_request)
                if wait_time > 0:
                    logger.warning(
                        f"Rate limit reached, waiting {wait_time:.2f} seconds"
                    )
                    await asyncio.sleep(wait_time)

            self.requests.append(now)


class DataManager:
    """
    Manages all market data operations for the trading system.

    Handles fetching historical and real-time data from Binance API,
    implements rate limiting, error handling with exponential backoff,
    and provides data caching mechanisms.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        cache_dir: str = "data_cache",
        max_retries: int = 3,
        base_delay: float = 1.0,
    ):
        """
        Initialize the DataManager.

        Args:
            api_key: Binance API key (optional for public endpoints)
            api_secret: Binance API secret (optional for public endpoints)
            cache_dir: Directory for caching market data
            max_retries: Maximum number of retry attempts
            base_delay: Base delay for exponential backoff (seconds)
        """
        self.client = Client(api_key, api_secret)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.rate_limiter = RateLimiter()

        # Cache for real-time data
        self._real_time_cache: Dict[str, Dict] = {}
        self._cache_timestamps: Dict[str, datetime] = {}
        self._cache_ttl = timedelta(seconds=30)  # 30 second TTL for real-time data

    async def fetch_historical_data(
        self,
        symbol: str,
        interval: str,
        limit: int = 500,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> MarketData:
        """
        Fetch historical OHLCV data from Binance.

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            interval: Kline interval (e.g., '1h', '4h', '1d')
            limit: Number of data points to fetch (max 1000)
            start_time: Start time for historical data
            end_time: End time for historical data

        Returns:
            MarketData object containing OHLCV data

        Raises:
            ValueError: If parameters are invalid
            BinanceAPIException: If API request fails
        """
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Symbol must be a non-empty string")

        if not interval or not isinstance(interval, str):
            raise ValueError("Interval must be a non-empty string")

        if limit <= 0 or limit > 1000:
            raise ValueError("Limit must be between 1 and 1000")

        # Check cache first
        cached_data = self._get_cached_historical_data(
            symbol, interval, limit, start_time, end_time
        )
        if cached_data is not None:
            logger.info(f"Retrieved cached historical data for {symbol} {interval}")
            return cached_data

        # Prepare parameters
        params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}

        if start_time:
            params["startTime"] = int(start_time.timestamp() * 1000)
        if end_time:
            params["endTime"] = int(end_time.timestamp() * 1000)

        # Fetch data with retry logic
        klines = await self._make_api_request(
            self.client.get_historical_klines, **params
        )

        if not klines:
            raise ValueError(f"No data returned for {symbol} {interval}")

        # Convert to MarketData
        market_data = self._convert_klines_to_market_data(klines, symbol, interval)

        # Cache the data
        self._cache_historical_data(market_data, limit, start_time, end_time)

        logger.info(
            f"Fetched {len(market_data.timestamp)} data points for {symbol} {interval}"
        )
        return market_data

    async def get_real_time_data(self, symbol: str) -> Dict:
        """
        Get real-time ticker data for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')

        Returns:
            Dictionary containing current price, volume, and other ticker data

        Raises:
            ValueError: If symbol is invalid
            BinanceAPIException: If API request fails
        """
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Symbol must be a non-empty string")

        symbol = symbol.upper()

        # Check cache first
        if self._is_real_time_cache_valid(symbol):
            logger.debug(f"Retrieved cached real-time data for {symbol}")
            return self._real_time_cache[symbol]

        # Fetch fresh data
        ticker_data = await self._make_api_request(
            self.client.get_ticker, symbol=symbol
        )

        # Update cache
        self._real_time_cache[symbol] = ticker_data
        self._cache_timestamps[symbol] = datetime.now()

        logger.debug(f"Fetched real-time data for {symbol}")
        return ticker_data

    async def update_data_cache(self, symbol: str, timeframe: str) -> None:
        """
        Update cached data for a specific symbol and timeframe.

        Args:
            symbol: Trading pair symbol
            timeframe: Timeframe to update
        """
        try:
            # Fetch latest data
            await self.fetch_historical_data(symbol, timeframe, limit=100)
            logger.info(f"Updated cache for {symbol} {timeframe}")
        except Exception as e:
            logger.error(f"Failed to update cache for {symbol} {timeframe}: {e}")
            raise

    def validate_data_integrity(self, data: pd.DataFrame) -> bool:
        """
        Validate the integrity of OHLCV data.

        Args:
            data: DataFrame with OHLCV data

        Returns:
            True if data is valid, False otherwise
        """
        if data.empty:
            logger.warning("Data is empty")
            return False

        required_columns = ["open", "high", "low", "close", "volume"]
        if not all(col in data.columns for col in required_columns):
            logger.error(f"Missing required columns. Expected: {required_columns}")
            return False

        # Check for negative prices
        price_columns = ["open", "high", "low", "close"]
        for col in price_columns:
            if (data[col] <= 0).any():
                logger.error(f"Found non-positive values in {col}")
                return False

        # Check OHLC relationships
        invalid_ohlc = (
            (data["high"] < data["low"])
            | (data["high"] < data["open"])
            | (data["high"] < data["close"])
            | (data["low"] > data["open"])
            | (data["low"] > data["close"])
        )

        if invalid_ohlc.any():
            logger.error("Found invalid OHLC relationships")
            return False

        # Check for negative volume
        if (data["volume"] < 0).any():
            logger.error("Found negative volume values")
            return False

        # Check for missing data (NaN values)
        if data.isnull().any().any():
            logger.warning("Found missing data (NaN values)")
            return False

        logger.debug("Data integrity validation passed")
        return True

    def handle_missing_data(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """
        Handle missing data by attempting to fetch from cache or API.

        Args:
            symbol: Trading pair symbol
            timeframe: Timeframe for the data

        Returns:
            DataFrame with available data, may be empty if no data found
        """
        logger.warning(f"Handling missing data for {symbol} {timeframe}")

        try:
            # Try to get cached data first
            cached_data = self._get_cached_historical_data(symbol, timeframe, 100)
            if cached_data is not None:
                logger.info(f"Retrieved cached data for missing {symbol} {timeframe}")
                return cached_data.to_dataframe()

            # If no cache, try to fetch fresh data
            market_data = asyncio.run(
                self.fetch_historical_data(symbol, timeframe, 100)
            )
            logger.info(f"Fetched fresh data for missing {symbol} {timeframe}")
            return market_data.to_dataframe()

        except Exception as e:
            logger.error(f"Failed to handle missing data for {symbol} {timeframe}: {e}")
            return pd.DataFrame()

    async def _make_api_request(self, func, **kwargs):
        """
        Make an API request with rate limiting and exponential backoff retry.

        Args:
            func: API function to call
            **kwargs: Arguments for the API function

        Returns:
            API response data

        Raises:
            BinanceAPIException: If all retry attempts fail
        """
        await self.rate_limiter.acquire()

        for attempt in range(self.max_retries):
            try:
                return func(**kwargs)

            except BinanceRequestException as e:
                if attempt == self.max_retries - 1:
                    logger.error(
                        f"API request failed after {self.max_retries} attempts: {e}"
                    )
                    raise

                delay = self.base_delay * (2**attempt)
                logger.warning(
                    f"API request failed (attempt {attempt + 1}), retrying in {delay}s: {e}"
                )
                await asyncio.sleep(delay)

            except BinanceAPIException as e:
                # Don't retry on API errors (invalid parameters, etc.)
                logger.error(f"Binance API error: {e}")
                raise

            except Exception as e:
                if attempt == self.max_retries - 1:
                    logger.error(
                        f"Unexpected error after {self.max_retries} attempts: {e}"
                    )
                    raise

                delay = self.base_delay * (2**attempt)
                logger.warning(
                    f"Unexpected error (attempt {attempt + 1}), retrying in {delay}s: {e}"
                )
                await asyncio.sleep(delay)

    def _convert_klines_to_market_data(
        self, klines: List, symbol: str, interval: str
    ) -> MarketData:
        """Convert Binance klines data to MarketData object."""
        timestamps = []
        opens = []
        highs = []
        lows = []
        closes = []
        volumes = []

        for kline in klines:
            timestamps.append(datetime.fromtimestamp(kline[0] / 1000))
            opens.append(float(kline[1]))
            highs.append(float(kline[2]))
            lows.append(float(kline[3]))
            closes.append(float(kline[4]))
            volumes.append(float(kline[5]))

        return MarketData(
            symbol=symbol,
            timeframe=interval,
            open=opens,
            high=highs,
            low=lows,
            close=closes,
            volume=volumes,
            timestamp=timestamps,
        )

    def _get_cache_filename(self, symbol: str, interval: str) -> Path:
        """Generate cache filename for symbol and interval."""
        return self.cache_dir / f"{symbol}_{interval}_cache.json"

    def _get_cached_historical_data(
        self,
        symbol: str,
        interval: str,
        limit: int,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> Optional[MarketData]:
        """Retrieve cached historical data if available and valid."""
        cache_file = self._get_cache_filename(symbol, interval)

        if not cache_file.exists():
            return None

        try:
            with open(cache_file, "r") as f:
                cache_data = json.load(f)

            # Check if cache is recent enough (within 1 hour for historical data)
            cache_time = datetime.fromisoformat(cache_data["timestamp"])
            if datetime.now() - cache_time > timedelta(hours=1):
                return None

            # Convert back to MarketData
            market_data = MarketData(
                symbol=cache_data["symbol"],
                timeframe=cache_data["timeframe"],
                open=cache_data["open"],
                high=cache_data["high"],
                low=cache_data["low"],
                close=cache_data["close"],
                volume=cache_data["volume"],
                timestamp=[
                    datetime.fromisoformat(ts) for ts in cache_data["timestamps"]
                ],
            )

            return market_data

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(f"Invalid cache file {cache_file}: {e}")
            return None

    def _cache_historical_data(
        self,
        market_data: MarketData,
        limit: int,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> None:
        """Cache historical data to local storage."""
        cache_file = self._get_cache_filename(market_data.symbol, market_data.timeframe)

        cache_data = {
            "symbol": market_data.symbol,
            "timeframe": market_data.timeframe,
            "open": market_data.open,
            "high": market_data.high,
            "low": market_data.low,
            "close": market_data.close,
            "volume": market_data.volume,
            "timestamps": [ts.isoformat() for ts in market_data.timestamp],
            "timestamp": datetime.now().isoformat(),
            "limit": limit,
            "start_time": start_time.isoformat() if start_time else None,
            "end_time": end_time.isoformat() if end_time else None,
        }

        try:
            with open(cache_file, "w") as f:
                json.dump(cache_data, f)
            logger.debug(f"Cached data to {cache_file}")
        except Exception as e:
            logger.warning(f"Failed to cache data to {cache_file}: {e}")

    def _is_real_time_cache_valid(self, symbol: str) -> bool:
        """Check if real-time cache is valid for a symbol."""
        if symbol not in self._real_time_cache or symbol not in self._cache_timestamps:
            return False

        cache_age = datetime.now() - self._cache_timestamps[symbol]
        return cache_age < self._cache_ttl

    def clear_cache(self) -> None:
        """Clear all cached data."""
        # Clear file cache
        for cache_file in self.cache_dir.glob("*_cache.json"):
            try:
                cache_file.unlink()
                logger.info(f"Deleted cache file: {cache_file}")
            except Exception as e:
                logger.warning(f"Failed to delete cache file {cache_file}: {e}")

        # Clear memory cache
        self._real_time_cache.clear()
        self._cache_timestamps.clear()

        logger.info("Cleared all cached data")

    def get_cache_info(self) -> Dict:
        """Get information about cached data."""
        cache_files = list(self.cache_dir.glob("*_cache.json"))

        info = {
            "cache_directory": str(self.cache_dir),
            "historical_cache_files": len(cache_files),
            "real_time_cache_entries": len(self._real_time_cache),
            "cache_files": [],
        }

        for cache_file in cache_files:
            try:
                stat = cache_file.stat()
                info["cache_files"].append({
                    "filename": cache_file.name,
                    "size_bytes": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
            except Exception as e:
                logger.warning(f"Failed to get info for cache file {cache_file}: {e}")

        return info
