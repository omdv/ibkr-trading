import pandas as pd
from loguru import logger

class PerformanceReport:
    """
    Calculates backtest performance metrics.
    """
    def __init__(self, trades_df: pd.DataFrame):
        self.trades_df = trades_df

    def generate_report(self) -> dict:
        """
        Calculates Win Rate, Loss Rate, Drawdown, Expectancy, Profit Factor.
        """
        if self.trades_df.empty:
            logger.warning("No trades to report.")
            return {}

        # Ensure NetPnL column exists
        if 'NetPnL' not in self.trades_df.columns:
            logger.error("Trades DataFrame missing 'NetPnL' column.")
            return {}

        df = self.trades_df.copy()
        total_trades = len(df)
        wins = df[df['NetPnL'] > 0]
        losses = df[df['NetPnL'] <= 0]

        win_count = len(wins)
        loss_count = len(losses)

        win_rate = win_count / total_trades if total_trades > 0 else 0
        loss_rate = loss_count / total_trades if total_trades > 0 else 0

        avg_win = wins['NetPnL'].mean() if win_count > 0 else 0
        avg_loss = losses['NetPnL'].mean() if loss_count > 0 else 0

        total_pnl = df['NetPnL'].sum()

        # Profit Factor: Gross Profit / Gross Loss
        gross_profit = wins['NetPnL'].sum()
        gross_loss = abs(losses['NetPnL'].sum())
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        # Expectancy: (WinRate * AvgWin) + (LossRate * AvgLoss) -> wait, loss is negative usually.
        # Here AvgLoss is negative, so sum is correct.
        expectancy = (win_rate * avg_win) + (loss_rate * avg_loss)

        # Drawdown
        # Need cumulative PnL series
        df['CumulativePnL'] = df['NetPnL'].cumsum()
        df['Peak'] = df['CumulativePnL'].cummax()
        df['Drawdown'] = df['CumulativePnL'] - df['Peak']
        max_drawdown = df['Drawdown'].min() # Negative value

        report = {
            "Total Trades": total_trades,
            "Win Rate": win_rate,
            "Loss Rate": loss_rate,
            "Avg Win": avg_win,
            "Avg Loss": avg_loss,
            "Total PnL": total_pnl,
            "Profit Factor": profit_factor,
            "Expectancy": expectancy,
            "Max Drawdown": max_drawdown
        }

        logger.info("Performance Report Generated:")
        for k, v in report.items():
            logger.info(f"  {k}: {v:.2f}")

        return report
