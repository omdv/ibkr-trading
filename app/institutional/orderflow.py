from typing import List, Tuple
from loguru import logger
from models.bar import Bar

class OrderFlow:
    """
    Analyzes Buy vs Sell Imbalance.
    Approximation using Bars if Tick data not available:
    - Close > Open -> Treat as Buy Volume dominance?
    - Or calculate UpTicks vs DownTicks if available.

    For Phase 3: "Use Tick by Tick or Time & Sales".
    Since we are using 1-min bars in the bot loop, we need a way to get T&S or approximated flow.
    IB API provides `reqTickByTickData` or `reqMktData` with generic ticks.

    Assumption: We will use a simplified Bar-based approximation for now,
    or assume we have access to recent ticks.
    """

    @staticmethod
    def calculate_imbalance(ticks: List[Tuple[float, int, str]]) -> float:
        """
        Calculates imbalance from a list of ticks [(price, size, 'BID'/'ASK')].
        Returns (BuyVol - SellVol) / (BuyVol + SellVol).
        Range: -1.0 to 1.0.
        """
        buy_vol = 0
        sell_vol = 0

        for price, size, side in ticks:
            if side == 'ASK': # Trade at Ask = Aggressive Buy
                buy_vol += size
            elif side == 'BID': # Trade at Bid = Aggressive Sell
                sell_vol += size

        total_vol = buy_vol + sell_vol
        if total_vol == 0:
            return 0.0

        imbalance = (buy_vol - sell_vol) / total_vol
        return imbalance

    @staticmethod
    def check_imbalance(symbol: str, imbalance: float, threshold: float = 0.3) -> bool:
        """
        Returns True if Imbalance > Threshold (Bullish).
        """
        if imbalance >= threshold:
            return True
        else:
            logger.debug(f"Order Flow Filter Failed for {symbol}: Imbalance {imbalance:.2f} < {threshold}")
            return False
