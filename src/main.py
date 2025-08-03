#!/usr/bin/env python3
"""
SMA Divergence Trading System - Main Entry Point

This is the main entry point for the SMA divergence trading system.
Currently sets up the basic project structure and configuration.
"""

import sys

from config import config_manager
from utils.logging_config import setup_logging


def main():
    """Main application entry point."""
    # Load configuration
    config = config_manager.load_config()

    # Setup logging
    logger = setup_logging(
        log_level=config.system.log_level, log_file="sma_trading_system.log"
    )

    logger.info("SMA Divergence Trading System starting...")
    logger.info(f"Loaded configuration for {len(config.trading.symbols)} trading pairs")
    logger.info(f"SMA periods: {config.trading.sma_periods}")
    logger.info(f"Timeframes: {config.trading.timeframes}")

    # Validate configuration
    if config_manager.validate_config():
        logger.info("Configuration validation passed")
    else:
        logger.error("Configuration validation failed")
        return 1

    logger.info("Project structure and configuration setup complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
