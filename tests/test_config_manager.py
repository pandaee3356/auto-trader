"""
Unit tests for configuration management in the SMA divergence trading system.
"""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from src.config import ConfigManager, TradingConfig, get_config, load_config


class TestTradingConfig:
    """Test cases for TradingConfig data class."""

    def test_default_config(self):
        """Test default configuration values."""
        config = TradingConfig()

        assert config.symbols == ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
        assert config.sma_fast == 30
        assert config.sma_medium == 45
        assert config.sma_slow == 60
        assert config.trend_timeframe == "4h"
        assert config.entry_timeframe == "1h"
        assert config.risk_per_trade == 0.02
        assert config.max_daily_loss == 0.06
        assert config.max_drawdown == 0.15
        assert config.atr_multiplier == 2.0
        assert config.risk_reward_ratios == [2.0, 3.0]

    def test_custom_config(self):
        """Test custom configuration values."""
        config = TradingConfig(
            symbols=["ADAUSDT", "DOTUSDT"],
            sma_fast=20,
            sma_medium=50,
            sma_slow=100,
            risk_per_trade=0.01,
        )

        assert config.symbols == ["ADAUSDT", "DOTUSDT"]
        assert config.sma_fast == 20
        assert config.sma_medium == 50
        assert config.sma_slow == 100
        assert config.risk_per_trade == 0.01


class TestConfigManager:
    """Test cases for ConfigManager class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config_manager = ConfigManager()

    def test_init(self):
        """Test ConfigManager initialization."""
        manager = ConfigManager()
        assert manager.config is None
        assert manager.config_path is None

        manager_with_path = ConfigManager("test_config.yaml")
        assert manager_with_path.config_path == "test_config.yaml"

    def test_validate_config_valid(self):
        """Test validation of valid configuration."""
        config = TradingConfig()
        # Should not raise any exception
        self.config_manager.validate_config(config)

    def test_validate_config_empty_symbols(self):
        """Test validation with empty symbols list."""
        config = TradingConfig(symbols=[])

        with pytest.raises(
            ValueError, match="At least one trading symbol must be specified"
        ):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_symbol(self):
        """Test validation with invalid symbol."""
        config = TradingConfig(symbols=["BTCUSDT", ""])

        with pytest.raises(ValueError, match="Invalid symbol"):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_sma_periods(self):
        """Test validation with invalid SMA periods."""
        # Negative period
        config = TradingConfig(sma_fast=-10)
        with pytest.raises(ValueError, match="SMA periods must be positive"):
            self.config_manager.validate_config(config)

        # Wrong order
        config = TradingConfig(sma_fast=60, sma_medium=45, sma_slow=30)
        with pytest.raises(ValueError, match="SMA periods must be in ascending order"):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_timeframe(self):
        """Test validation with invalid timeframe."""
        config = TradingConfig(trend_timeframe="invalid")

        with pytest.raises(ValueError, match="Invalid trend timeframe"):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_risk_parameters(self):
        """Test validation with invalid risk parameters."""
        # Risk per trade too high
        config = TradingConfig(risk_per_trade=1.5)
        with pytest.raises(ValueError, match="Risk per trade must be between 0 and 1"):
            self.config_manager.validate_config(config)

        # Negative ATR multiplier
        config = TradingConfig(atr_multiplier=-1.0)
        with pytest.raises(ValueError, match="ATR multiplier must be positive"):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_risk_reward_ratios(self):
        """Test validation with invalid risk-reward ratios."""
        # Empty list
        config = TradingConfig(risk_reward_ratios=[])
        with pytest.raises(
            ValueError, match="At least one risk-reward ratio must be specified"
        ):
            self.config_manager.validate_config(config)

        # Negative ratio
        config = TradingConfig(risk_reward_ratios=[2.0, -1.0])
        with pytest.raises(ValueError, match="Risk-reward ratios must be positive"):
            self.config_manager.validate_config(config)

    def test_validate_config_invalid_system_settings(self):
        """Test validation with invalid system settings."""
        # Invalid log level
        config = TradingConfig(log_level="INVALID")
        with pytest.raises(ValueError, match="Invalid log level"):
            self.config_manager.validate_config(config)

        # Negative timeout
        config = TradingConfig(api_timeout=-10)
        with pytest.raises(ValueError, match="API timeout must be positive"):
            self.config_manager.validate_config(config)

    def test_parse_env_value(self):
        """Test environment variable value parsing."""
        # JSON list
        assert self.config_manager._parse_env_value('["BTC", "ETH"]') == ["BTC", "ETH"]

        # Boolean
        assert self.config_manager._parse_env_value("true") is True
        assert self.config_manager._parse_env_value("false") is False

        # Integer
        assert self.config_manager._parse_env_value("42") == 42

        # Float
        assert self.config_manager._parse_env_value("3.14") == 3.14

        # String
        assert self.config_manager._parse_env_value("hello") == "hello"

    @patch.dict(
        os.environ,
        {
            "TRADING_SYMBOLS": '["ADAUSDT", "DOTUSDT"]',
            "TRADING_SMA_FAST": "20",
            "TRADING_RISK_PER_TRADE": "0.01",
            "TRADING_LOG_LEVEL": "DEBUG",
        },
    )
    def test_apply_env_overrides(self):
        """Test application of environment variable overrides."""
        config_data = {
            "symbols": ["BTCUSDT"],
            "sma_fast": 30,
            "risk_per_trade": 0.02,
            "log_level": "INFO",
        }

        result = self.config_manager._apply_env_overrides(config_data)

        assert result["symbols"] == ["ADAUSDT", "DOTUSDT"]
        assert result["sma_fast"] == 20
        assert result["risk_per_trade"] == 0.01
        assert result["log_level"] == "DEBUG"

    def test_create_default_config_yaml(self):
        """Test creation of default YAML configuration."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"

            self.config_manager.create_default_config(str(config_path))

            assert config_path.exists()

            with open(config_path, "r") as f:
                data = yaml.safe_load(f)

            assert data["symbols"] == ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
            assert data["sma_fast"] == 30

    def test_create_default_config_json(self):
        """Test creation of default JSON configuration."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"

            self.config_manager.create_default_config(str(config_path))

            assert config_path.exists()

            with open(config_path, "r") as f:
                data = json.load(f)

            assert data["symbols"] == ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
            assert data["sma_fast"] == 30

    def test_load_config_yaml(self):
        """Test loading YAML configuration."""
        config_data = {
            "symbols": ["ADAUSDT"],
            "sma_fast": 20,
            "sma_medium": 50,
            "sma_slow": 100,
            "risk_per_trade": 0.01,
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"

            with open(config_path, "w") as f:
                yaml.dump(config_data, f)

            manager = ConfigManager(str(config_path))
            config = manager.load_config()

            assert config.symbols == ["ADAUSDT"]
            assert config.sma_fast == 20
            assert config.risk_per_trade == 0.01

    def test_load_config_json(self):
        """Test loading JSON configuration."""
        config_data = {
            "symbols": ["ADAUSDT"],
            "sma_fast": 20,
            "sma_medium": 50,
            "sma_slow": 100,
            "risk_per_trade": 0.01,
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"

            with open(config_path, "w") as f:
                json.dump(config_data, f)

            manager = ConfigManager(str(config_path))
            config = manager.load_config()

            assert config.symbols == ["ADAUSDT"]
            assert config.sma_fast == 20
            assert config.risk_per_trade == 0.01

    def test_load_config_invalid_format(self):
        """Test loading configuration with invalid format."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.txt"

            with open(config_path, "w") as f:
                f.write("invalid content")

            manager = ConfigManager(str(config_path))

            with pytest.raises(
                ValueError, match="Unsupported configuration file format"
            ):
                manager.load_config()

    def test_load_config_invalid_yaml(self):
        """Test loading invalid YAML configuration."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"

            with open(config_path, "w") as f:
                f.write("invalid: yaml: content:")

            manager = ConfigManager(str(config_path))

            with pytest.raises(ValueError, match="Failed to parse configuration file"):
                manager.load_config()

    def test_load_config_creates_default_when_missing(self):
        """Test that default config is created when file is missing."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config" / "config.yaml"

            manager = ConfigManager(str(config_path))
            config = manager.load_config()

            # Should create default config
            assert config_path.exists()
            assert config.symbols == ["BTCUSDT", "ETHUSDT", "BNBUSDT"]

    def test_get_methods_without_config(self):
        """Test getter methods when config is not loaded."""
        manager = ConfigManager()

        with pytest.raises(ValueError, match="Configuration not loaded"):
            manager.get_trading_pairs()

        with pytest.raises(ValueError, match="Configuration not loaded"):
            manager.get_sma_periods()

        with pytest.raises(ValueError, match="Configuration not loaded"):
            manager.get_risk_parameters()

    def test_get_methods_with_config(self):
        """Test getter methods when config is loaded."""
        config = TradingConfig(
            symbols=["ADAUSDT"],
            sma_fast=20,
            sma_medium=50,
            sma_slow=100,
            risk_per_trade=0.01,
        )

        self.config_manager.config = config

        assert self.config_manager.get_trading_pairs() == ["ADAUSDT"]
        assert self.config_manager.get_sma_periods() == (20, 50, 100)

        risk_params = self.config_manager.get_risk_parameters()
        assert risk_params["risk_per_trade"] == 0.01

        timeframes = self.config_manager.get_timeframes()
        assert timeframes["trend"] == "4h"
        assert timeframes["entry"] == "1h"

    def test_save_config(self):
        """Test saving configuration to file."""
        config = TradingConfig(symbols=["ADAUSDT"], sma_fast=20)
        self.config_manager.config = config

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "saved_config.yaml"

            self.config_manager.save_config(str(config_path))

            assert config_path.exists()

            with open(config_path, "r") as f:
                data = yaml.safe_load(f)

            assert data["symbols"] == ["ADAUSDT"]
            assert data["sma_fast"] == 20

    def test_save_config_without_config(self):
        """Test saving when no config is loaded."""
        manager = ConfigManager()

        with pytest.raises(ValueError, match="No configuration to save"):
            manager.save_config("test.yaml")

    def test_reload_config(self):
        """Test reloading configuration."""
        config_data = {"symbols": ["ADAUSDT"], "sma_fast": 20}

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"

            with open(config_path, "w") as f:
                yaml.dump(config_data, f)

            manager = ConfigManager(str(config_path))
            config1 = manager.load_config()

            # Modify file
            config_data["sma_fast"] = 25
            with open(config_path, "w") as f:
                yaml.dump(config_data, f)

            # Reload
            config2 = manager.reload_config()

            assert config1.sma_fast == 20
            assert config2.sma_fast == 25


class TestGlobalFunctions:
    """Test cases for global configuration functions."""

    def test_get_config(self):
        """Test get_config function."""
        # Mock the global config manager
        with patch("src.config.config_manager") as mock_manager:
            mock_config = TradingConfig()
            mock_manager.config = mock_config

            result = get_config()
            assert result == mock_config

    def test_load_config(self):
        """Test load_config function."""
        with patch("src.config.config_manager") as mock_manager:
            mock_config = TradingConfig()
            mock_manager.load_config.return_value = mock_config

            result = load_config("test.yaml")

            mock_manager.load_config.assert_called_once_with("test.yaml")
            assert result == mock_config
