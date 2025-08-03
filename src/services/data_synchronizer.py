"""
Market data validation and synchronization module.

This module provides functionality for validating data integrity,
detecting missing data, and synchronizing data across multiple timeframes.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from ..models.data_models import MarketData
from .data_manager import DataManager

logger = logging.getLogger(__name__)


class DataSynchronizer:
    """
    Handles market data validation and synchronization across timeframes.

    Provides methods for data integrity validation, missing data detection,
    and synchronization of market data across multiple timeframes.
    """

    def __init__(self, data_manager: DataManager):
        """
        Initialize the DataSynchronizer.

        Args:
            data_manager: DataManager instance for fetching data
        """
        self.data_manager = data_manager
        self._timeframe_hierarchy = {
            "1m": 1,
            "3m": 3,
            "5m": 5,
            "15m": 15,
            "30m": 30,
            "1h": 60,
            "2h": 120,
            "4h": 240,
            "6h": 360,
            "8h": 480,
            "12h": 720,
            "1d": 1440,
            "3d": 4320,
            "1w": 10080,
            "1M": 43200,  # Approximate
        }

    def validate_ohlcv_data(self, data: MarketData) -> Tuple[bool, List[str]]:
        """
        Validate OHLCV data integrity with detailed error reporting.

        Args:
            data: MarketData object to validate

        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []

        try:
            # Basic structure validation
            if not data.symbol or not isinstance(data.symbol, str):
                errors.append("Invalid or missing symbol")

            if not data.timeframe or not isinstance(data.timeframe, str):
                errors.append("Invalid or missing timeframe")

            # Check data length consistency
            lengths = [
                len(data.open),
                len(data.high),
                len(data.low),
                len(data.close),
                len(data.volume),
                len(data.timestamp),
            ]

            if not all(length == lengths[0] for length in lengths):
                errors.append("Inconsistent data array lengths")
                return False, errors

            if lengths[0] == 0:
                errors.append("Empty data arrays")
                return False, errors

            # Validate individual data points
            for i in range(len(data.open)):
                # Check for non-positive prices
                if data.open[i] <= 0:
                    errors.append(
                        f"Non-positive open price at index {i}: {data.open[i]}"
                    )
                if data.high[i] <= 0:
                    errors.append(
                        f"Non-positive high price at index {i}: {data.high[i]}"
                    )
                if data.low[i] <= 0:
                    errors.append(f"Non-positive low price at index {i}: {data.low[i]}")
                if data.close[i] <= 0:
                    errors.append(
                        f"Non-positive close price at index {i}: {data.close[i]}"
                    )

                # Check for negative volume
                if data.volume[i] < 0:
                    errors.append(f"Negative volume at index {i}: {data.volume[i]}")

                # Validate OHLC relationships
                if not (data.low[i] <= data.open[i] <= data.high[i]):
                    errors.append(
                        f"Invalid OHLC relationship at index {i}: open {data.open[i]} not between low {data.low[i]} and high {data.high[i]}"
                    )

                if not (data.low[i] <= data.close[i] <= data.high[i]):
                    errors.append(
                        f"Invalid OHLC relationship at index {i}: close {data.close[i]} not between low {data.low[i]} and high {data.high[i]}"
                    )

                # Check for extreme price movements (potential data errors)
                if i > 0:
                    prev_close = data.close[i - 1]
                    current_open = data.open[i]

                    # Check for gaps larger than 50% (potential data error)
                    gap_percentage = abs(current_open - prev_close) / prev_close
                    if gap_percentage > 0.5:
                        errors.append(
                            f"Extreme price gap at index {i}: {gap_percentage:.2%} between {prev_close} and {current_open}"
                        )

            # Validate timestamp ordering and consistency
            for i in range(1, len(data.timestamp)):
                if data.timestamp[i] <= data.timestamp[i - 1]:
                    errors.append(
                        f"Non-chronological timestamps at index {i}: {data.timestamp[i]} <= {data.timestamp[i - 1]}"
                    )

            # Check for reasonable timestamp intervals
            if len(data.timestamp) > 1:
                expected_interval = self._get_timeframe_minutes(data.timeframe)
                if expected_interval:
                    for i in range(1, len(data.timestamp)):
                        actual_interval = (
                            data.timestamp[i] - data.timestamp[i - 1]
                        ).total_seconds() / 60
                        if (
                            abs(actual_interval - expected_interval)
                            > expected_interval * 0.1
                        ):  # 10% tolerance
                            errors.append(
                                f"Unexpected timestamp interval at index {i}: {actual_interval} minutes (expected ~{expected_interval})"
                            )

            return len(errors) == 0, errors

        except Exception as e:
            errors.append(f"Validation error: {str(e)}")
            return False, errors

    def detect_missing_data(
        self, data: MarketData, expected_start: datetime, expected_end: datetime
    ) -> List[Tuple[datetime, datetime]]:
        """
        Detect missing data gaps in the time series.

        Args:
            data: MarketData object to check
            expected_start: Expected start time for the data
            expected_end: Expected end time for the data

        Returns:
            List of (gap_start, gap_end) tuples representing missing data periods
        """
        if not data.timestamp:
            return [(expected_start, expected_end)]

        gaps = []
        timeframe_minutes = self._get_timeframe_minutes(data.timeframe)

        if not timeframe_minutes:
            logger.warning(f"Unknown timeframe: {data.timeframe}")
            return gaps

        expected_interval = timedelta(minutes=timeframe_minutes)

        # Check gap before first data point
        if data.timestamp[0] > expected_start + expected_interval:
            gaps.append((expected_start, data.timestamp[0] - expected_interval))

        # Check gaps between data points
        for i in range(1, len(data.timestamp)):
            expected_next = data.timestamp[i - 1] + expected_interval
            actual_next = data.timestamp[i]

            if actual_next > expected_next + timedelta(
                minutes=timeframe_minutes * 0.1
            ):  # 10% tolerance
                gaps.append((expected_next, actual_next - expected_interval))

        # Check gap after last data point
        if data.timestamp[-1] < expected_end - expected_interval:
            gaps.append((data.timestamp[-1] + expected_interval, expected_end))

        return gaps

    async def fill_missing_data(
        self, symbol: str, timeframe: str, gaps: List[Tuple[datetime, datetime]]
    ) -> Dict[str, MarketData]:
        """
        Attempt to fill missing data gaps by fetching from the API.

        Args:
            symbol: Trading pair symbol
            timeframe: Timeframe for the data
            gaps: List of (start, end) tuples representing missing periods

        Returns:
            Dictionary mapping gap identifier to fetched MarketData
        """
        filled_data = {}

        for i, (gap_start, gap_end) in enumerate(gaps):
            try:
                logger.info(
                    f"Attempting to fill gap {i + 1}/{len(gaps)} for {symbol} {timeframe}: {gap_start} to {gap_end}"
                )

                # Calculate number of data points needed
                timeframe_minutes = self._get_timeframe_minutes(timeframe)
                if not timeframe_minutes:
                    continue

                gap_duration = (gap_end - gap_start).total_seconds() / 60
                limit = min(
                    int(gap_duration / timeframe_minutes) + 1, 1000
                )  # Binance limit

                # Fetch data for the gap
                gap_data = await self.data_manager.fetch_historical_data(
                    symbol=symbol,
                    interval=timeframe,
                    limit=limit,
                    start_time=gap_start,
                    end_time=gap_end,
                )

                filled_data[f"gap_{i}"] = gap_data
                logger.info(
                    f"Successfully filled gap {i + 1} with {len(gap_data.timestamp)} data points"
                )

            except Exception as e:
                logger.error(
                    f"Failed to fill gap {i + 1} for {symbol} {timeframe}: {e}"
                )
                continue

        return filled_data

    def synchronize_timeframes(
        self, data_dict: Dict[str, MarketData], reference_timeframe: str = "1h"
    ) -> Dict[str, MarketData]:
        """
        Synchronize data across multiple timeframes to ensure consistency.

        Args:
            data_dict: Dictionary mapping timeframe to MarketData
            reference_timeframe: Timeframe to use as reference for synchronization

        Returns:
            Dictionary of synchronized MarketData objects
        """
        if reference_timeframe not in data_dict:
            logger.error(f"Reference timeframe {reference_timeframe} not found in data")
            return data_dict

        reference_data = data_dict[reference_timeframe]
        synchronized_data = {reference_timeframe: reference_data}

        # Get reference time range
        if not reference_data.timestamp:
            logger.warning("Reference data is empty")
            return data_dict

        ref_start = reference_data.timestamp[0]
        ref_end = reference_data.timestamp[-1]

        logger.info(
            f"Synchronizing timeframes to reference period: {ref_start} to {ref_end}"
        )

        for timeframe, data in data_dict.items():
            if timeframe == reference_timeframe:
                continue

            try:
                # Filter data to match reference time range
                filtered_data = self._filter_data_by_time_range(
                    data, ref_start, ref_end
                )

                # Validate the filtered data
                is_valid, errors = self.validate_ohlcv_data(filtered_data)
                if not is_valid:
                    logger.warning(
                        f"Validation errors in {timeframe} after synchronization: {errors[:3]}"
                    )  # Show first 3 errors

                synchronized_data[timeframe] = filtered_data
                logger.info(
                    f"Synchronized {timeframe}: {len(filtered_data.timestamp)} data points"
                )

            except Exception as e:
                logger.error(f"Failed to synchronize {timeframe}: {e}")
                synchronized_data[timeframe] = data  # Keep original data

        return synchronized_data

    def validate_cross_timeframe_consistency(
        self, data_dict: Dict[str, MarketData]
    ) -> Dict[str, List[str]]:
        """
        Validate consistency across multiple timeframes.

        Args:
            data_dict: Dictionary mapping timeframe to MarketData

        Returns:
            Dictionary mapping timeframe to list of consistency errors
        """
        errors_by_timeframe = {}

        # Sort timeframes by their duration (shortest first)
        sorted_timeframes = sorted(
            data_dict.keys(),
            key=lambda tf: self._get_timeframe_minutes(tf) or float("inf"),
        )

        for i, timeframe in enumerate(sorted_timeframes):
            errors = []
            data = data_dict[timeframe]

            # Check against higher timeframes
            for j in range(i + 1, len(sorted_timeframes)):
                higher_timeframe = sorted_timeframes[j]
                higher_data = data_dict[higher_timeframe]

                consistency_errors = self._check_timeframe_consistency(
                    data, higher_data, timeframe, higher_timeframe
                )
                errors.extend(consistency_errors)

            errors_by_timeframe[timeframe] = errors

        return errors_by_timeframe

    def _get_timeframe_minutes(self, timeframe: str) -> Optional[int]:
        """Get the number of minutes for a given timeframe."""
        return self._timeframe_hierarchy.get(timeframe)

    def _filter_data_by_time_range(
        self, data: MarketData, start_time: datetime, end_time: datetime
    ) -> MarketData:
        """Filter MarketData to include only data within the specified time range."""
        if not data.timestamp:
            return data

        # Find indices within the time range
        start_idx = None
        end_idx = None

        for i, timestamp in enumerate(data.timestamp):
            if start_idx is None and timestamp >= start_time:
                start_idx = i
            if timestamp <= end_time:
                end_idx = i

        if start_idx is None or end_idx is None:
            # No data in range, return empty data without validation
            empty_data = object.__new__(MarketData)
            empty_data.symbol = data.symbol
            empty_data.timeframe = data.timeframe
            empty_data.open = []
            empty_data.high = []
            empty_data.low = []
            empty_data.close = []
            empty_data.volume = []
            empty_data.timestamp = []
            return empty_data

        # Slice the data
        return MarketData(
            symbol=data.symbol,
            timeframe=data.timeframe,
            open=data.open[start_idx : end_idx + 1],
            high=data.high[start_idx : end_idx + 1],
            low=data.low[start_idx : end_idx + 1],
            close=data.close[start_idx : end_idx + 1],
            volume=data.volume[start_idx : end_idx + 1],
            timestamp=data.timestamp[start_idx : end_idx + 1],
        )

    def _check_timeframe_consistency(
        self,
        lower_data: MarketData,
        higher_data: MarketData,
        lower_tf: str,
        higher_tf: str,
    ) -> List[str]:
        """Check consistency between two timeframes."""
        errors = []

        if not lower_data.timestamp or not higher_data.timestamp:
            return errors

        lower_minutes = self._get_timeframe_minutes(lower_tf)
        higher_minutes = self._get_timeframe_minutes(higher_tf)

        if not lower_minutes or not higher_minutes:
            return errors

        # Check if higher timeframe is actually higher
        if higher_minutes <= lower_minutes:
            return errors

        # For each higher timeframe candle, check if it's consistent with lower timeframe candles
        for i, higher_timestamp in enumerate(higher_data.timestamp):
            # Find corresponding lower timeframe candles
            candle_start = higher_timestamp - timedelta(minutes=higher_minutes)
            candle_end = higher_timestamp

            corresponding_candles = []
            for j, lower_timestamp in enumerate(lower_data.timestamp):
                if candle_start <= lower_timestamp < candle_end:
                    corresponding_candles.append(j)

            if not corresponding_candles:
                continue

            # Calculate expected OHLCV from lower timeframe data
            expected_open = lower_data.open[corresponding_candles[0]]
            expected_close = lower_data.close[corresponding_candles[-1]]
            expected_high = max(lower_data.high[j] for j in corresponding_candles)
            expected_low = min(lower_data.low[j] for j in corresponding_candles)
            expected_volume = sum(lower_data.volume[j] for j in corresponding_candles)

            # Compare with higher timeframe data
            tolerance = 0.001  # 0.1% tolerance for floating point comparison

            if abs(higher_data.open[i] - expected_open) / expected_open > tolerance:
                errors.append(
                    f"Open price mismatch at {higher_timestamp}: {higher_tf}={higher_data.open[i]}, expected from {lower_tf}={expected_open}"
                )

            if abs(higher_data.close[i] - expected_close) / expected_close > tolerance:
                errors.append(
                    f"Close price mismatch at {higher_timestamp}: {higher_tf}={higher_data.close[i]}, expected from {lower_tf}={expected_close}"
                )

            if abs(higher_data.high[i] - expected_high) / expected_high > tolerance:
                errors.append(
                    f"High price mismatch at {higher_timestamp}: {higher_tf}={higher_data.high[i]}, expected from {lower_tf}={expected_high}"
                )

            if abs(higher_data.low[i] - expected_low) / expected_low > tolerance:
                errors.append(
                    f"Low price mismatch at {higher_timestamp}: {higher_tf}={higher_data.low[i]}, expected from {lower_tf}={expected_low}"
                )

            if (
                abs(higher_data.volume[i] - expected_volume) / expected_volume
                > tolerance
            ):
                errors.append(
                    f"Volume mismatch at {higher_timestamp}: {higher_tf}={higher_data.volume[i]}, expected from {lower_tf}={expected_volume}"
                )

        return errors

    async def ensure_data_quality(
        self,
        symbol: str,
        timeframes: List[str],
        start_time: datetime,
        end_time: datetime,
    ) -> Dict[str, MarketData]:
        """
        Ensure data quality across multiple timeframes by validating, detecting gaps, and filling missing data.

        Args:
            symbol: Trading pair symbol
            timeframes: List of timeframes to ensure quality for
            start_time: Start time for the data period
            end_time: End time for the data period

        Returns:
            Dictionary mapping timeframe to quality-assured MarketData
        """
        quality_data = {}

        for timeframe in timeframes:
            try:
                logger.info(f"Ensuring data quality for {symbol} {timeframe}")

                # Fetch initial data
                data = await self.data_manager.fetch_historical_data(
                    symbol=symbol,
                    interval=timeframe,
                    start_time=start_time,
                    end_time=end_time,
                    limit=1000,
                )

                # Validate data integrity
                is_valid, errors = self.validate_ohlcv_data(data)
                if not is_valid:
                    logger.warning(
                        f"Data validation errors for {symbol} {timeframe}: {errors[:5]}"
                    )  # Show first 5 errors

                # Detect missing data
                gaps = self.detect_missing_data(data, start_time, end_time)
                if gaps:
                    logger.info(f"Found {len(gaps)} data gaps for {symbol} {timeframe}")

                    # Attempt to fill gaps
                    filled_data = await self.fill_missing_data(symbol, timeframe, gaps)

                    # Merge filled data with original data
                    if filled_data:
                        data = self._merge_data_with_gaps(data, filled_data)
                        logger.info(f"Merged gap data for {symbol} {timeframe}")

                quality_data[timeframe] = data

            except Exception as e:
                logger.error(
                    f"Failed to ensure data quality for {symbol} {timeframe}: {e}"
                )
                # Try to get cached data as fallback
                try:
                    fallback_data = self.data_manager.handle_missing_data(
                        symbol, timeframe
                    )
                    if not fallback_data.empty:
                        quality_data[timeframe] = MarketData.from_dataframe(
                            fallback_data, symbol, timeframe
                        )
                        logger.info(f"Used fallback data for {symbol} {timeframe}")
                except Exception as fallback_error:
                    logger.error(
                        f"Fallback data also failed for {symbol} {timeframe}: {fallback_error}"
                    )

        return quality_data

    def _merge_data_with_gaps(
        self, original_data: MarketData, gap_data: Dict[str, MarketData]
    ) -> MarketData:
        """Merge original data with gap-filled data."""
        if not gap_data:
            return original_data

        # Combine all data points
        all_timestamps = list(original_data.timestamp)
        all_opens = list(original_data.open)
        all_highs = list(original_data.high)
        all_lows = list(original_data.low)
        all_closes = list(original_data.close)
        all_volumes = list(original_data.volume)

        for gap_market_data in gap_data.values():
            all_timestamps.extend(gap_market_data.timestamp)
            all_opens.extend(gap_market_data.open)
            all_highs.extend(gap_market_data.high)
            all_lows.extend(gap_market_data.low)
            all_closes.extend(gap_market_data.close)
            all_volumes.extend(gap_market_data.volume)

        # Sort by timestamp
        combined = list(
            zip(all_timestamps, all_opens, all_highs, all_lows, all_closes, all_volumes)
        )
        combined.sort(key=lambda x: x[0])

        # Remove duplicates (keep first occurrence)
        seen_timestamps = set()
        unique_data = []
        for item in combined:
            if item[0] not in seen_timestamps:
                seen_timestamps.add(item[0])
                unique_data.append(item)

        # Unpack back to separate lists
        if unique_data:
            timestamps, opens, highs, lows, closes, volumes = zip(*unique_data)
            return MarketData(
                symbol=original_data.symbol,
                timeframe=original_data.timeframe,
                open=list(opens),
                high=list(highs),
                low=list(lows),
                close=list(closes),
                volume=list(volumes),
                timestamp=list(timestamps),
            )
        else:
            return original_data
