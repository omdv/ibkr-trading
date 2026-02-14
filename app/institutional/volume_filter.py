from typing import List
from models.bar import Bar
from loguru import logger

class VolumeFilter:
    """
    Checks if current volume is significantly higher than average.
    """
    @staticmethod
    def calculate_relative_volume(bars: List[Bar], period: int = 20) -> float:
        """
        Returns Relative Volume (Current / Average).
        """
        if len(bars) < period + 1:
            return 1.0 # Not enough data

        current_vol = bars[-1].volume

        # Calculate SMA of volume (excluding current bar)
        avg_vol = sum(b.volume for b in bars[-(period+1):-1]) / period

        if avg_vol == 0:
            return 1.0

        return current_vol / avg_vol

    @staticmethod
    def check(symbol: str, bars: List[Bar], threshold: float = 1.2) -> bool:
        """
        Returns True if Relative Volume >= threshold.
        """
        rvol = VolumeFilter.calculate_relative_volume(bars)
        if rvol >= threshold:
            return True
        else:
            logger.debug(f"Volume Filter Failed for {symbol}: RVol {rvol:.2f} < {threshold}")
            return False
