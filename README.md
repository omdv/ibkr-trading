# IBKR Trading Bot

## Overview
A professional-grade automated trading bot for Interactive Brokers (IBKR), designed for stability, risk management, and modular strategy execution.
This bot uses `ib-async` for asynchronous communication with IB Gateway/TWS.

## Features

### Phase 1: Core Stability & Safe Execution
- **Robust Connection**: Auto-reconnect logic.
- **Safe Execution**:
  - No Market Orders (Marketable Limit only).
  - Mandatory Stop Loss on every trade.
  - Bracket Orders (Parent + Stop).
- **Risk Management**:
  - Daily Loss Limit (default $100).
  - Max Trades per Day.
  - Kill Switch.
- **Logging**: Structured execution logs in CSV.
- **Backtesting**: Engine to replay historical data.

### Phase 2: Strategy & Trade Management
- **Breakout Strategy**:
  - Logic A: Clear Breakout (Price > Resistance + Volume Surge).
  - Logic B: Breakout + Retest (Price > Resistance -> Retest -> Bounce).
- **Advanced Trade Management**:
  - **Stage 1**: Sell 50% at +$50 Net PnL, Move Stop to Breakeven.
  - **Stage 2**: Sell 90% of remaining at +$100 PnL (Open), Leave 10% Runner.
  - **Stage 3**: Trailing Stop on Runner based on rising supports.
- **Dynamic Position Sizing**: Based on Account Risk % and Stop Distance.
- **Dynamic Stop Loss**: Based on Last Support (Lowest Low) or Strong Support.

## Structure

- `app/core/`: Connectivity (`ib_client.py`), Execution (`execution.py`), Trade Management (`trade_manager.py`), Main Loop (`bot.py`).
- `app/risk/`: Risk rules (`manager.py`).
- `app/strategy/`: Strategy logic (`breakout.py`), indicators (`indicators.py`).
- `app/backtest/`: Simulation engine (`engine.py`).
- `app/logs/`: Trade logging (`logger.py`).
- `app/data/`: Data loading (`loader.py`).
- `app/models/`: Data models (`filled_trade.py`, `bar.py`).

## Setup

1. **Install Dependencies**:
   ```bash
   pip install -r app/requirements.txt
   ```

2. **Configure**:
   Copy `.env.example` to `.env` and edit settings:
   ```bash
   cp .env.example .env
   ```

3. **Run**:
   ```bash
   python3 app/main.py
   ```

## Backtesting

To run a backtest (requires historical data CSV in `data/`):
```python
# Create a script or modify engine usage
from backtest.engine import BacktestEngine
# ...
```

## Testing

Run unit tests:
```bash
export PYTHONPATH=$PYTHONPATH:$(pwd)/app
python3 tests/test_breakout.py
python3 tests/test_trade_manager.py
```
