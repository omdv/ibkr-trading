from typing import List
from models.bar import Bar
from loguru import logger

class VWAP:
    @staticmethod
    def calculate(bars: List[Bar]) -> float:
        """
        Calculates intraday VWAP.
        VWAP = Sum(Volume * Typical Price) / Sum(Volume)
        """
        if not bars:
            return 0.0

        cum_pv = 0.0
        cum_vol = 0

        # In a real scenario, we should filter bars to start from Session Open.
        # Here we assume passed bars are intraday session.
        for bar in bars:
            typical_price = (bar.high + bar.low + bar.close) / 3
            cum_pv += typical_price * bar.volume
            cum_vol += bar.volume

        if cum_vol == 0:
            return 0.0

        return cum_pv / cum_vol

    @staticmethod
    def check(symbol: str, current_price: float, vwap: float, trend: str = "UP") -> bool:
        """
        Returns True if price is above VWAP (for Long).
        """
        if current_price >= vwap:
            return True
        else:
            logger.debug(f"VWAP Filter Failed for {symbol}: {current_price} < {vwap}")
            return False
