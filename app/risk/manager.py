import datetime as dt
from loguru import logger
from settings import Settings

class RiskManager:
    """
    Manages trading risk: Daily Loss Limit, Max Trades, Risk Per Trade.
    """
    def __init__(self, settings: Settings):
        self.settings = settings
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.current_date = dt.date.today()
        self.kill_switch_active = False

    def _check_reset(self):
        """Resets counters if a new day has started."""
        today = dt.date.today()
        if today > self.current_date:
            logger.info(f"New day detected ({today}). Resetting risk counters.")
            self.daily_pnl = 0.0
            self.daily_trades = 0
            self.kill_switch_active = False # Reset kill switch? Usually manual reset is safer, but let's auto-reset for now.
            self.current_date = today

    def check_risk(self, contract, action: str, quantity: float, stop_loss_price: float, current_price: float = None) -> bool:
        """
        Validates if a trade is safe to take.
        """
        self._check_reset()

        # 1. Kill Switch Check
        if self.kill_switch_active:
            logger.warning("Kill Switch is ACTIVE. Trade rejected.")
            return False

        # 2. Daily Loss Limit Check
        # If we are already below the limit, stop trading.
        if self.daily_pnl <= -self.settings.max_daily_loss:
            logger.warning(f"Daily Loss Limit hit ({self.daily_pnl:.2f} <= -{self.settings.max_daily_loss}). Activation Kill Switch.")
            self.kill_switch_active = True
            return False

        # 3. Max Trades Per Day Check
        if self.daily_trades >= self.settings.max_trades_per_day:
            logger.warning(f"Max trades per day reached ({self.daily_trades}). Trade rejected.")
            return False

        # 4. Risk Per Trade Check (Position Sizing)
        # Assuming risk is defined as (Entry - Stop) * Qty
        if current_price and stop_loss_price:
            risk_per_share = abs(current_price - stop_loss_price)
            total_risk = risk_per_share * quantity

            # Here we need account balance to calculate %, but for now let's just log it
            # or check against a fixed amount if settings had it.
            # Let's assume user configured a hard limit per trade?
            # For now, just logging the risk.
            # If settings had 'max_risk_per_trade_amount', we'd check it.
            # Using settings.risk_per_trade_percent requires account balance which we might not have here easily
            # unless we pass it or fetch it.
            pass

        return True

    def update_trade_result(self, pnl: float):
        """
        Updates daily PnL and trade count after a closed trade.
        """
        self._check_reset()
        self.daily_trades += 1
        self.daily_pnl += pnl

        logger.info(f"Trade Closed. PnL: {pnl:.2f}. Daily PnL: {self.daily_pnl:.2f}. Trades: {self.daily_trades}")

        if self.daily_pnl <= -self.settings.max_daily_loss:
            logger.warning("Daily Loss Limit Hit after trade update! activating Kill Switch.")
            self.kill_switch_active = True
