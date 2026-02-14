import pandas as pd
from loguru import logger
from core.execution import ExecutionHandler
from risk.manager import RiskManager
from logs.logger import TradeLogger
from backtest.reporting import PerformanceReport

class BacktestEngine:
    """
    Simple event-driven backtester.
    """
    def __init__(self, data_loader, strategy, risk_manager):
        self.data_loader = data_loader
        self.strategy = strategy
        self.risk_manager = risk_manager
        self.trades = [] # List of closed trades
        self.equity = 10000.0 # Initial capital

    def run(self, symbol, start_date, end_date):
        """
        Runs the backtest.
        """
        # Load data
        df = self.data_loader.load_from_csv(f"{symbol}.csv") # Simplified
        if df.empty:
            logger.error("No data for backtest.")
            return

        logger.info("Starting Backtest on {}...", symbol)

        # Simple Backtest Loop
        entry_price = 0.0
        stop_loss = 0.0
        take_profit = 0.0
        position = 0 # 1 for Long, -1 for Short
        entry_time = None

        commission = 1.0 # per trade
        slippage = 0.01 # per share

        for index, row in df.iterrows():
            close = row['close']
            high = row['high']
            low = row['low']
            timestamp = row['date'] if 'date' in row else index

            # Check Exit if in position
            if position != 0:
                exit_price = 0.0
                exit_reason = ""

                # Check Stop Loss
                if position == 1 and low <= stop_loss:
                    exit_price = stop_loss - slippage
                    exit_reason = "SL"
                elif position == -1 and high >= stop_loss:
                    exit_price = stop_loss + slippage
                    exit_reason = "SL"

                # Check Take Profit
                elif position == 1 and high >= take_profit:
                    exit_price = take_profit
                    exit_reason = "TP"
                elif position == -1 and low <= take_profit:
                    exit_price = take_profit
                    exit_reason = "TP"

                if exit_price != 0:
                    pnl = (exit_price - entry_price) * position * 100 # 100 shares
                    net_pnl = pnl - (commission * 2) # Entry + Exit comm

                    if self.risk_manager:
                        self.risk_manager.update_trade_result(net_pnl)

                    self.trades.append({
                        "Entry Time": entry_time,
                        "Exit Time": timestamp,
                        "Entry Price": entry_price,
                        "Exit Price": exit_price,
                        "PnL": pnl,
                        "NetPnL": net_pnl,
                        "Reason": exit_reason
                    })

                    self.equity += net_pnl
                    position = 0
                    logger.info(f"Trade Closed: {exit_reason} PnL: {pnl:.2f} Net: {net_pnl:.2f}")
                    continue # Skip entry on same bar

            # Check Entry (Mock Strategy: Random or Simple MA)
            # For this Phase 1, we just need the engine to support it.
            # Let's say we buy if close > open (Bullish candle) and not in position
            if position == 0:
                if close > row['open']:
                    # Risk Check
                    if self.risk_manager:
                         # We need to construct a Mock Contract for check_risk
                         # But check_risk (in simple form) just needs quantity and price for now if generic.
                         # Actually check_risk takes (contract, action, qty, sl, price).
                         # We can pass None for contract if RiskManager handles it (it does, mostly just checks limits).
                         if not self.risk_manager.check_risk(None, 'BUY', 100, low - 0.5, current_price=close):
                             continue

                    entry_price = close + slippage
                    stop_loss = low - 0.5 # Tight stop
                    take_profit = close + (close - stop_loss) * 2 # 1:2 RR
                    position = 1
                    entry_time = timestamp
                    logger.info(f"Entered Long @ {entry_price:.2f} SL: {stop_loss:.2f} TP: {take_profit:.2f}")

        # Generate Report
        if self.trades:
            df_trades = pd.DataFrame(self.trades)
            report = PerformanceReport(df_trades)
            report.generate_report()
            return df_trades
        else:
            logger.warning("No trades generated.")
            return pd.DataFrame()
