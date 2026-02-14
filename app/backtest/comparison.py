import pandas as pd
from loguru import logger
from backtest.engine import BacktestEngine
from backtest.reporting import PerformanceReport
from strategy.breakout import BreakoutStrategy
from risk.manager import RiskManager
from settings import Settings
from institutional.scoring import InstitutionalFilter

class ComparativeBacktest:
    def __init__(self, data_loader, strategy):
        self.data_loader = data_loader
        self.strategy = strategy
        # Mock risk manager for backtest
        from risk.manager import RiskManager
        try:
             s = Settings()
        except:
             class MockS:
                 max_daily_loss = 1000
                 max_trades_per_day = 100
             s = MockS()
        self.risk_manager = RiskManager(s)

    def run(self, symbol: str, df: pd.DataFrame):
        # 1. Run WITH Filters
        logger.info(f"--- Running Backtest WITH Institutional Filters ---")
        engine_with = BacktestEngine(self.data_loader, self.strategy, self.risk_manager)

        # Override filters explicitly
        engine_with.institutional_filter.vwap_enabled = True
        engine_with.institutional_filter.volume_enabled = True
        engine_with.institutional_filter.min_score = 1

        engine_with.run(symbol, df)
        stats_with = self._get_stats(engine_with)

        # 2. Run WITHOUT Filters
        logger.info(f"--- Running Backtest WITHOUT Institutional Filters ---")
        engine_without = BacktestEngine(self.data_loader, self.strategy, self.risk_manager)

        # Override filters explicitly
        engine_without.institutional_filter.vwap_enabled = False
        engine_without.institutional_filter.volume_enabled = False
        engine_without.institutional_filter.orderflow_enabled = False
        engine_without.institutional_filter.level2_enabled = False
        engine_without.institutional_filter.min_score = 0

        engine_without.run(symbol, df)
        stats_without = self._get_stats(engine_without)

        self._print_comparison(stats_with, stats_without)

    def _get_stats(self, engine):
        trades = engine.trade_manager.closed_trades + engine.trade_manager.active_trades
        if not trades:
            return {}

        data = []
        for t in trades:
             # Calculate net pnl
             net = t.total_pnl - t.commission
             data.append({"NetPnL": net})

        df = pd.DataFrame(data)
        if df.empty:
            return {}

        report = PerformanceReport(df)
        return report.generate_report()

    def _print_comparison(self, with_stats, without_stats):
        print("\n==========================================")
        print(f"      INSTITUTIONAL FILTER COMPARISON     ")
        print("==========================================")
        print(f"{'Metric':<20} | {'With Filter':<15} | {'Without Filter':<15}")
        print("-" * 56)

        metrics = ["Total Trades", "Win Rate", "Profit Factor", "Total PnL", "Max Drawdown"]

        for m in metrics:
            val1 = with_stats.get(m, 0)
            val2 = without_stats.get(m, 0)

            s1 = f"{val1:.2f}" if isinstance(val1, (float, int)) else str(val1)
            s2 = f"{val2:.2f}" if isinstance(val2, (float, int)) else str(val2)

            print(f"{m:<20} | {s1:<15} | {s2:<15}")
        print("==========================================\n")
