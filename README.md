# Gold Digger Bot

Automated XAUUSD (Gold) trading bot for MetaTrader 5 with multi-timeframe trend-following strategy.

## Requirements

- Python 3.11+
- MetaTrader 5 Terminal (installed and running)
- MySQL 8.0+ (shared with Gold Digger Dashboard)
- Windows OS (required for MetaTrader5 library)

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/gold-digger-bot.git
cd gold-digger-bot
```

2. Create virtual environment:
```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Copy environment file and configure:
```bash
copy .env.example .env
```

5. Edit `.env` with your settings:
   - Database credentials (same as Laravel dashboard)
   - MT5 account credentials
   - Trading parameters

## Configuration

### Database
The bot shares the MySQL database with the Laravel dashboard. Use the same database credentials but consider creating a separate database user with limited permissions:

```sql
CREATE USER 'gold_digger_bot'@'localhost' IDENTIFIED BY 'your_password';
GRANT SELECT, INSERT, UPDATE ON gold_digger.* TO 'gold_digger_bot'@'localhost';
FLUSH PRIVILEGES;
```

### MetaTrader 5
1. Install MT5 terminal from your broker (Octa)
2. Log in to your trading account
3. Enable "Allow Algo Trading" in Tools > Options > Expert Advisors
4. Keep MT5 terminal running while bot is active

## Usage

### Start the bot:
```bash
python run.py
```

### Run as Windows service:
```bash
python run.py --service
```

### Run in demo mode (no actual trades):
```bash
python run.py --demo
```

## Architecture

```
gold-digger-bot/
├── src/
│   ├── config.py          # Environment configuration
│   ├── database.py        # SQLAlchemy connection
│   ├── main.py            # Entry point
│   ├── models/            # ORM models
│   ├── mt5/               # MT5 integration
│   │   ├── connector.py   # Connection management
│   │   ├── market_data.py # Price & indicators
│   │   └── orders.py      # Order operations
│   ├── trading/           # Trading logic
│   │   ├── strategy.py    # Signal generation
│   │   ├── risk.py        # Risk management
│   │   └── execution.py   # Trade execution
│   └── services/          # Support services
│       ├── sync.py        # Database sync
│       └── logger.py      # Logging
└── tests/                 # Unit tests
```

## Strategy Overview

The bot uses a multi-timeframe EMA crossover strategy:

1. **Trend Detection** (H1): EMA fast/slow crossover determines trend direction
2. **Entry Signal** (M15): Wait for pullback and continuation signal
3. **ADX Filter**: Only trade when ADX > threshold (strong trend)
4. **Position Sizing**: Risk-based lot calculation using ATR for stop loss

### Take Profit Levels
- **TP1**: Close 50% at first target
- **TP2**: Close 30% at second target
- **TP3**: Close remaining 20% at final target

## Safety Features

- Daily loss limit enforcement
- Maximum concurrent trade limit
- Session filtering (London/New York only)
- Automatic reconnection on disconnect
- Graceful shutdown handling

## Testing

```bash
pytest tests/ -v
```

## License

MIT License
