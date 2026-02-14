from typing import List, Tuple
from loguru import logger
from models.bar import Bar

class Level2:
    """
    Analyzes Market Depth.
    Compares Bid Size vs Ask Size near current price.
    """

    @staticmethod
    def calculate_depth_ratio(bids: List[Tuple[float, int]], asks: List[Tuple[float, int]], price_range: float = 0.05) -> float:
        """
        Calculates Bid/Ask size ratio within `price_range` of current price.
        Returns: BidSize / AskSize.
        Ratio > 1.0 implies more support.
        """
        # We need current price. Let's assume bids/asks are sorted.
        if not bids or not asks:
            return 1.0

        mid_price = (bids[0][0] + asks[0][0]) / 2.0

        bid_vol = sum(size for price, size in bids if price >= mid_price - price_range)
        ask_vol = sum(size for price, size in asks if price <= mid_price + price_range)

        if ask_vol == 0:
            return 10.0 # High ratio if no sellers

        ratio = bid_vol / ask_vol
        return ratio

    @staticmethod
    def check_depth(symbol: str, ratio: float, threshold: float = 1.0) -> bool:
        """
        Returns True if Ratio >= Threshold (Bullish).
        """
        if ratio >= threshold:
            return True
        else:
            logger.debug(f"Level 2 Filter Failed for {symbol}: Ratio {ratio:.2f} < {threshold}")
            return False
