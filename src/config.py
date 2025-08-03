"""
Configuration management for the SMA divergence trading system.

This module provides centralized configuration handling with support for
JSON/YAML files, environment variable overrides, and validation.
"""

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

logger = logging.getLogger(__name__)


@dataclass
class TradingConfig:
    """Configuration data class for trading parameters."""

    # Trading pairs
    symbols: List[str] = field(
        default_factory=lambda: ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
    )

    # SMA periods
    sma_fast: int = 30
    sma_medium: int = 45
    sma_slow: int = 60

    # Timeframes
    trend_timeframe: str = "4h"  # or '1d'
    entry_timeframe: str = "1h"  # or '15m'

    # Risk management
    risk_per_trade: float = 0.02  # 2%
    max_daily_loss: float = 0.06  # 6%
    max_drawdown: float = 0.15  # 15%

    # Stop loss and take profit
    atr_multiplier: float = 2.0
    risk_reward_ratios: List[float] = field(default_factory=lambda: [2.0, 3.0])

    # API credentials
    google_sheets_credentials: str = "credentials.json"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Backtesting
    backtest_start_date: str = "2023-01-01"
    backtest_end_date: str = "2024-01-01"

    # System settings
    log_level: str = "INFO"
    data_cache_duration: int = 300  # seconds
    api_timeout: int = 30  # seconds
    max_retries: int = 3


class ConfigManager:
    """Manages configuration loading, validation, and environment variable overrides."""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize the configuration manager.

        Args:
            config_path: Path to the configuration file. If None, uses default locations.
        """
        self.config_path = config_path
        self.config: Optional[TradingConfig] = None
        self._env_prefix = "TRADING_"

    def load_config(self, config_path: Optional[str] = None) -> TradingConfig:
        """
        Load configuration from file with environment variable overrides.

        Args:
            config_path: Path to configuration file. If None, uses instance config_path.

        Returns:
            TradingConfig: Loaded and validated configuration.

        Raises:
            FileNotFoundError: If config file doesn't exist and no default can be created.
            ValueError: If configuration is invalid.
        """
        if config_path:
            self.config_path = config_path

        # Try to load from specified path or default locations
        config_data = self._load_config_file()

        # Apply environment variable overrides
        config_data = self._apply_env_overrides(config_data)

        # Create TradingConfig instance
        try:
            self.config = TradingConfig(**config_data)
        except TypeError as e:
            raise ValueError(f"Invalid configuration parameters: {e}")

        # Validate the configuration
        self.validate_config(self.config)

        logger.info(f"Configuration loaded successfully from {self.config_path}")
        return self.config

    def _load_config_file(self) -> Dict[str, Any]:
        """Load configuration from file."""
        config_paths = self._get_config_paths()

        for path in config_paths:
            if path.exists():
                self.config_path = str(path)
                return self._parse_config_file(path)

        # No config file found, create default
        default_path = config_paths[0]  # Use first path as default
        logger.warning(
            f"No configuration file found. Creating default at {default_path}"
        )
        self.create_default_config(str(default_path))
        self.config_path = str(default_path)
        return self._parse_config_file(default_path)

    def _get_config_paths(self) -> List[Path]:
        """Get list of possible configuration file paths."""
        if self.config_path:
            return [Path(self.config_path)]

        # Default configuration file locations
        return [
            Path("config/config.yaml"),
            Path("config/config.json"),
            Path("config.yaml"),
            Path("config.json"),
        ]

    def _parse_config_file(self, path: Path) -> Dict[str, Any]:
        """Parse configuration file based on extension."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                if path.suffix.lower() in [".yaml", ".yml"]:
                    return yaml.safe_load(f) or {}
                elif path.suffix.lower() == ".json":
                    return json.load(f)
                else:
                    raise ValueError(
                        f"Unsupported configuration file format: {path.suffix}"
                    )
        except Exception as e:
            raise ValueError(f"Failed to parse configuration file {path}: {e}")

    def _apply_env_overrides(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
        """Apply environment variable overrides to configuration."""
        env_overrides = {}

        # Get all environment variables with the trading prefix
        for key, value in os.environ.items():
            if key.startswith(self._env_prefix):
                config_key = key[len(self._env_prefix) :].lower()
                env_overrides[config_key] = self._parse_env_value(value)

        # Apply overrides
        config_data.update(env_overrides)

        if env_overrides:
            logger.info(f"Applied {len(env_overrides)} environment variable overrides")

        return config_data

    def _parse_env_value(self, value: str) -> Union[str, int, float, bool, List]:
        """Parse environment variable value to appropriate type."""
        # Try to parse as JSON first (for lists and complex types)
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass

        # Try boolean
        if value.lower() in ("true", "false"):
            return value.lower() == "true"

        # Try integer
        try:
            return int(value)
        except ValueError:
            pass

        # Try float
        try:
            return float(value)
        except ValueError:
            pass

        # Return as string
        return value

    def validate_config(self, config: TradingConfig) -> None:
        """
        Validate configuration parameters.

        Args:
            config: Configuration to validate.

        Raises:
            ValueError: If configuration is invalid.
        """
        # Validate symbols
        if not config.symbols:
            raise ValueError("At least one trading symbol must be specified")

        for symbol in config.symbols:
            if not isinstance(symbol, str) or not symbol:
                raise ValueError(f"Invalid symbol: {symbol}")

        # Validate SMA periods
        if not (config.sma_fast > 0 and config.sma_medium > 0 and config.sma_slow > 0):
            raise ValueError("SMA periods must be positive")

        if not (config.sma_fast < config.sma_medium < config.sma_slow):
            raise ValueError(
                "SMA periods must be in ascending order (fast < medium < slow)"
            )

        # Validate timeframes
        valid_timeframes = [
            "1m",
            "3m",
            "5m",
            "15m",
            "30m",
            "1h",
            "2h",
            "4h",
            "6h",
            "8h",
            "12h",
            "1d",
            "3d",
            "1w",
            "1M",
        ]
        if config.trend_timeframe not in valid_timeframes:
            raise ValueError(f"Invalid trend timeframe: {config.trend_timeframe}")

        if config.entry_timeframe not in valid_timeframes:
            raise ValueError(f"Invalid entry timeframe: {config.entry_timeframe}")

        # Validate risk parameters
        if not 0 < config.risk_per_trade <= 1:
            raise ValueError("Risk per trade must be between 0 and 1")

        if not 0 < config.max_daily_loss <= 1:
            raise ValueError("Max daily loss must be between 0 and 1")

        if not 0 < config.max_drawdown <= 1:
            raise ValueError("Max drawdown must be between 0 and 1")

        if config.atr_multiplier <= 0:
            raise ValueError("ATR multiplier must be positive")

        # Validate risk-reward ratios
        if not config.risk_reward_ratios:
            raise ValueError("At least one risk-reward ratio must be specified")

        for ratio in config.risk_reward_ratios:
            if ratio <= 0:
                raise ValueError("Risk-reward ratios must be positive")

        # Validate system settings
        valid_log_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if config.log_level not in valid_log_levels:
            raise ValueError(f"Invalid log level: {config.log_level}")

        if config.data_cache_duration < 0:
            raise ValueError("Data cache duration must be non-negative")

        if config.api_timeout <= 0:
            raise ValueError("API timeout must be positive")

        if config.max_retries < 0:
            raise ValueError("Max retries must be non-negative")

        logger.info("Configuration validation passed")

    def create_default_config(self, config_path: str) -> None:
        """
        Create a default configuration file.

        Args:
            config_path: Path where to create the default configuration.
        """
        default_config = TradingConfig()
        config_dict = asdict(default_config)

        # Ensure directory exists
        Path(config_path).parent.mkdir(parents=True, exist_ok=True)

        # Determine format based on file extension
        path = Path(config_path)

        try:
            with open(config_path, "w", encoding="utf-8") as f:
                if path.suffix.lower() in [".yaml", ".yml"]:
                    yaml.dump(config_dict, f, default_flow_style=False, indent=2)
                elif path.suffix.lower() == ".json":
                    json.dump(config_dict, f, indent=2)
                else:
                    # Default to YAML
                    yaml.dump(config_dict, f, default_flow_style=False, indent=2)

            logger.info(f"Default configuration created at {config_path}")
        except Exception as e:
            raise ValueError(f"Failed to create default configuration: {e}")

    def get_trading_pairs(self) -> List[str]:
        """Get list of trading pairs."""
        if not self.config:
            raise ValueError("Configuration not loaded")
        return self.config.symbols

    def get_sma_periods(self) -> tuple[int, int, int]:
        """Get SMA periods as tuple (fast, medium, slow)."""
        if not self.config:
            raise ValueError("Configuration not loaded")
        return (self.config.sma_fast, self.config.sma_medium, self.config.sma_slow)

    def get_risk_parameters(self) -> Dict[str, float]:
        """Get risk management parameters."""
        if not self.config:
            raise ValueError("Configuration not loaded")

        return {
            "risk_per_trade": self.config.risk_per_trade,
            "max_daily_loss": self.config.max_daily_loss,
            "max_drawdown": self.config.max_drawdown,
            "atr_multiplier": self.config.atr_multiplier,
        }

    def get_timeframes(self) -> Dict[str, str]:
        """Get timeframe configuration."""
        if not self.config:
            raise ValueError("Configuration not loaded")

        return {
            "trend": self.config.trend_timeframe,
            "entry": self.config.entry_timeframe,
        }

    def get_api_credentials(self) -> Dict[str, str]:
        """Get API credentials."""
        if not self.config:
            raise ValueError("Configuration not loaded")

        return {
            "google_sheets_credentials": self.config.google_sheets_credentials,
            "telegram_bot_token": self.config.telegram_bot_token,
            "telegram_chat_id": self.config.telegram_chat_id,
        }

    def get_backtesting_config(self) -> Dict[str, str]:
        """Get backtesting configuration."""
        if not self.config:
            raise ValueError("Configuration not loaded")

        return {
            "start_date": self.config.backtest_start_date,
            "end_date": self.config.backtest_end_date,
        }

    def get_system_config(self) -> Dict[str, Any]:
        """Get system configuration."""
        if not self.config:
            raise ValueError("Configuration not loaded")

        return {
            "log_level": self.config.log_level,
            "data_cache_duration": self.config.data_cache_duration,
            "api_timeout": self.config.api_timeout,
            "max_retries": self.config.max_retries,
        }

    def reload_config(self) -> TradingConfig:
        """Reload configuration from file."""
        return self.load_config(self.config_path)

    def save_config(self, config_path: Optional[str] = None) -> None:
        """
        Save current configuration to file.

        Args:
            config_path: Path to save configuration. If None, uses current config_path.
        """
        if not self.config:
            raise ValueError("No configuration to save")

        save_path = config_path or self.config_path
        if not save_path:
            raise ValueError("No configuration path specified")

        config_dict = asdict(self.config)
        path = Path(save_path)

        # Ensure directory exists
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(save_path, "w", encoding="utf-8") as f:
                if path.suffix.lower() in [".yaml", ".yml"]:
                    yaml.dump(config_dict, f, default_flow_style=False, indent=2)
                elif path.suffix.lower() == ".json":
                    json.dump(config_dict, f, indent=2)
                else:
                    # Default to YAML
                    yaml.dump(config_dict, f, default_flow_style=False, indent=2)

            logger.info(f"Configuration saved to {save_path}")
        except Exception as e:
            raise ValueError(f"Failed to save configuration: {e}")


# Global configuration manager instance
config_manager = ConfigManager()


def get_config() -> TradingConfig:
    """Get the current configuration."""
    if not config_manager.config:
        config_manager.load_config()
    return config_manager.config


def load_config(config_path: Optional[str] = None) -> TradingConfig:
    """Load configuration from file."""
    return config_manager.load_config(config_path)


def reload_config() -> TradingConfig:
    """Reload configuration from file."""
    return config_manager.reload_config()
