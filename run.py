#!/usr/bin/env python
"""Runner script for Gold Digger Bot.

Provides simple CLI interface and Windows service capability.
"""

import argparse
import sys
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))


def run_bot(demo: bool = False) -> None:
    """Run the trading bot.

    Args:
        demo: Run in demo mode
    """
    from src.main import GoldDiggerBot

    bot = GoldDiggerBot(demo_mode=demo)
    bot.start()


def run_as_service() -> None:
    """Run as a Windows service (auto-restart on crash)."""
    import subprocess

    max_restarts = 10
    restart_count = 0
    restart_window = 3600  # Reset count after 1 hour of uptime
    last_start = time.time()

    while restart_count < max_restarts:
        print(f"Starting bot (attempt {restart_count + 1})...")

        try:
            result = subprocess.run(
                [sys.executable, "-m", "src.main"],
                cwd=Path(__file__).parent,
            )

            # Check if it ran for a while (likely intentional stop)
            uptime = time.time() - last_start
            if uptime > restart_window:
                restart_count = 0  # Reset counter

            if result.returncode == 0:
                print("Bot stopped normally")
                break

        except KeyboardInterrupt:
            print("Service stopped by user")
            break
        except Exception as e:
            print(f"Error: {e}")

        restart_count += 1
        last_start = time.time()

        if restart_count < max_restarts:
            wait_time = min(30 * restart_count, 300)  # Cap at 5 minutes
            print(f"Restarting in {wait_time} seconds...")
            time.sleep(wait_time)

    if restart_count >= max_restarts:
        print(f"Max restarts ({max_restarts}) exceeded. Stopping service.")


def check_config() -> bool:
    """Check if configuration is valid.

    Returns:
        True if config is valid
    """
    try:
        from src.config import config

        if config is None:
            print("ERROR: Configuration not loaded")
            print("Make sure .env file exists with required variables")
            return False

        # Check required settings
        if not config.mt5.account:
            print("ERROR: MT5_ACCOUNT not set in .env")
            return False

        if not config.mt5.password:
            print("ERROR: MT5_PASSWORD not set in .env")
            return False

        print("Configuration OK")
        print(f"  MT5 Account: {config.mt5.account}")
        print(f"  MT5 Server: {config.mt5.server}")
        print(f"  Database: {config.database.database}")
        print(f"  Symbol: {config.trading.symbol}")
        return True

    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_mt5_connection() -> bool:
    """Test MT5 connection.

    Returns:
        True if connection successful
    """
    try:
        from src.mt5.connector import MT5Connector

        print("Testing MT5 connection...")
        connector = MT5Connector()
        connector.connect()

        account = connector.get_account_info()
        print(f"  Connected to: {account.server}")
        print(f"  Account: {account.login}")
        print(f"  Balance: {account.balance:.2f} {account.currency}")
        print(f"  Leverage: 1:{account.leverage}")

        connector.disconnect()
        print("Connection test PASSED")
        return True

    except Exception as e:
        print(f"Connection test FAILED: {e}")
        return False


def test_database_connection() -> bool:
    """Test database connection.

    Returns:
        True if connection successful
    """
    try:
        from src.database import session_scope
        from src.models.bot_settings import BotSettings

        print("Testing database connection...")
        with session_scope() as session:
            # Simple query
            count = session.query(BotSettings).count()
            print(f"  Bot settings records: {count}")

        print("Database test PASSED")
        return True

    except Exception as e:
        print(f"Database test FAILED: {e}")
        return False


def main():
    """Main entry point for runner."""
    parser = argparse.ArgumentParser(
        description="Gold Digger Trading Bot Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py              Start the bot
  python run.py --demo       Start in demo mode (no real trades)
  python run.py --service    Run as auto-restart service
  python run.py --check      Check configuration
  python run.py --test-mt5   Test MT5 connection
  python run.py --test-db    Test database connection
        """,
    )

    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run in demo mode (no real trades)",
    )
    parser.add_argument(
        "--service",
        action="store_true",
        help="Run as Windows service with auto-restart",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check configuration and exit",
    )
    parser.add_argument(
        "--test-mt5",
        action="store_true",
        help="Test MT5 connection and exit",
    )
    parser.add_argument(
        "--test-db",
        action="store_true",
        help="Test database connection and exit",
    )

    args = parser.parse_args()

    # Check mode
    if args.check:
        sys.exit(0 if check_config() else 1)

    # Test MT5
    if args.test_mt5:
        if not check_config():
            sys.exit(1)
        sys.exit(0 if test_mt5_connection() else 1)

    # Test database
    if args.test_db:
        if not check_config():
            sys.exit(1)
        sys.exit(0 if test_database_connection() else 1)

    # Validate config before starting
    if not check_config():
        sys.exit(1)

    # Service mode
    if args.service:
        run_as_service()
    else:
        run_bot(demo=args.demo)


if __name__ == "__main__":
    main()
