"""Tests for configuration management."""

import sys
import tempfile
from pathlib import Path

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.config import ConfigManager, TradingConfig


class TestConfigManager:
    """Test cases for ConfigManager."""

    def test_default_config_creation(self):
        """Test that default configuration is created when no config file exists."""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "test_config.yaml"
            manager = ConfigManager(str(config_path))

            config = manager.load_config()

            # Verify config file was created
            assert config_path.exists()

            # Verify default values
            assert config.symbols == ["BTCUSDT", "ETHUSDT", "BNBUSDT"]
            assert config.sma_fast == 30
            assert config.sma_medium == 45
            assert config.sma_slow == 60
            assert config.risk_per_trade == 0.02

    def test_config_validation_success(self):
        """Test successful configuration validation."""
        manager = ConfigManager()
        manager.config = TradingConfig()  # Use default config

        # Should not raise any exception
        manager.validate_config(manager.config)

    def test_config_validation_invalid_sma_periods(self):
        """Test configuration validation with invalid SMA periods."""
        manager = ConfigManager()
        config = TradingConfig()
        # Set invalid SMA periods (not in ascending order)
        config.sma_fast = 60
        config.sma_medium = 45
        config.sma_slow = 30

        with pytest.raises(ValueError, match="SMA periods must be in ascending order"):
            manager.validate_config(config)

    def test_get_trading_pairs(self):
        """Test getting trading pairs."""
        manager = ConfigManager()
        manager.config = TradingConfig()

        pairs = manager.get_trading_pairs()
        assert isinstance(pairs, list)
        assert len(pairs) > 0
        assert "BTCUSDT" in pairs

    def test_get_sma_periods(self):
        """Test getting SMA periods as tuple."""
        manager = ConfigManager()
        manager.config = TradingConfig()

        fast, medium, slow = manager.get_sma_periods()
        assert fast == 30
        assert medium == 45
        assert slow == 60
        assert fast < medium < slow

    def test_get_risk_parameters(self):
        """Test getting risk parameters."""
        manager = ConfigManager()
        manager.config = TradingConfig()

        risk_params = manager.get_risk_parameters()
        assert isinstance(risk_params, dict)
        assert "risk_per_trade" in risk_params
        assert "max_daily_loss" in risk_params
        assert "max_drawdown" in risk_params
        assert risk_params["risk_per_trade"] == 0.02

    def test_get_timeframes(self):
        """Test getting timeframe configuration."""
        manager = ConfigManager()
        manager.config = TradingConfig()

        timeframes = manager.get_timeframes()
        assert isinstance(timeframes, dict)
        assert "trend" in timeframes
        assert "entry" in timeframes
        assert timeframes["trend"] == "4h"
        assert timeframes["entry"] == "1h"


if __name__ == "__main__":
    pytest.main([__file__])
