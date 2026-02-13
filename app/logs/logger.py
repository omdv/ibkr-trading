import csv
import os
from datetime import datetime
from loguru import logger
from ib_async import Execution, Contract, CommissionReport

class TradeLogger:
    """
    Logs trade executions and results to a CSV file and console.
    """
    def __init__(self, log_dir="logs", filename="trades.csv"):
        self.log_dir = log_dir
        self.filepath = os.path.join(log_dir, filename)
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)

        if not os.path.exists(self.filepath):
            with open(self.filepath, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Timestamp", "Symbol", "Action", "Quantity", "Price",
                    "Commission", "RealizedPnL", "NetPnL", "Notes"
                ])

    def log_execution(self, contract: Contract, execution: Execution, commission: CommissionReport = None):
        """
        Logs an execution to the CSV file.
        """
        timestamp = execution.time.strftime("%Y-%m-%d %H:%M:%S")
        symbol = contract.symbol
        action = execution.side
        qty = execution.shares
        price = execution.price
        comm = commission.commission if commission else 0.0
        pnl = commission.realizedPNL if commission else 0.0 # IB provides realized PnL on closing trades
        net_pnl = pnl - comm

        # Log to file
        with open(self.filepath, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp, symbol, action, qty, price, comm, pnl, net_pnl, ""
            ])

        logger.info(f"Execution Logged: {action} {qty} {symbol} @ {price} | Comm: {comm} | PnL: {pnl}")

    def log_trade_summary(self, entry_time, symbol, action, qty, entry_price, exit_price, commission, pnl, notes=""):
        """
        Logs a full round-trip trade summary (if calculated manually).
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        net_pnl = pnl - commission

        with open(self.filepath, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp, symbol, action, qty, entry_price, commission, pnl, net_pnl, notes
            ])
