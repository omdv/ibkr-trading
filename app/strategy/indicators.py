from typing import List, Tuple
from models.bar import Bar
import pandas as pd

class Indicators:
    @staticmethod
    def sma(bars: List[Bar], period: int) -> float:
        if len(bars) < period:
            return 0.0
        closes = [b.close for b in bars[-period:]]
        return sum(closes) / period

    @staticmethod
    def sma_volume(bars: List[Bar], period: int) -> float:
        if len(bars) < period:
            return 0.0
        volumes = [b.volume for b in bars[-period:]]
        return sum(volumes) / period

    @staticmethod
    def lowest_low(bars: List[Bar], period: int) -> float:
        if len(bars) < period:
            return 0.0
        lows = [b.low for b in bars[-period:]]
        return min(lows)

    @staticmethod
    def highest_high(bars: List[Bar], period: int) -> float:
        if len(bars) < period:
            return 0.0
        highs = [b.high for b in bars[-period:]]
        return max(highs)

    @staticmethod
    def find_strong_support(bars: List[Bar], period: int, tolerance: float = 0.02) -> float:
        """
        Finds a price level that has acted as support multiple times.
        Simple logic: Find the lowest low, check if other lows are near it.
        Or iterate through recent lows and cluster them.
        For simplicity: Most frequent low within tolerance.
        """
        if len(bars) < period:
            return 0.0

        recent_bars = bars[-period:]
        lows = sorted([b.low for b in recent_bars])

        # Simple implementation: lowest low that was touched at least twice within tolerance
        # Or just return the absolute lowest low if no strong support found
        # User defined: "Level Low repeated multiple times"

        potential_supports = []
        for i in range(len(lows)):
            count = 0
            base_price = lows[i]
            for j in range(len(lows)):
                if abs(lows[j] - base_price) <= tolerance:
                    count += 1
            if count >= 2: # At least 2 touches
                 potential_supports.append((base_price, count))

        if not potential_supports:
            return min(lows) # Fallback to Last Support

        # Return the one with most touches, or the lowest one among them
        potential_supports.sort(key=lambda x: (-x[1], x[0])) # Sort by count DESC, price ASC
        return potential_supports[0][0]

    @staticmethod
    def find_resistance(bars: List[Bar], period: int) -> float:
        """
        Resistance is simply the highest high for now, or similar logic to support.
        Let's use highest high of N periods.
        """
        return Indicators.highest_high(bars, period)
