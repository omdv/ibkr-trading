import csv
import os
from loguru import logger
from typing import Set

class ShariaFilter:
    """
    Ensures that only whitelisted symbols are traded.
    """
    def __init__(self, whitelist_path: str = "data/whitelist.csv", enabled: bool = True):
        self.whitelist_path = whitelist_path
        self.enabled = enabled
        self.whitelist: Set[str] = set()
        self._load_whitelist()

    def _load_whitelist(self):
        """Loads whitelist from CSV."""
        if not self.enabled:
            return

        if not os.path.exists(self.whitelist_path):
            logger.warning(f"Whitelist file not found at {self.whitelist_path}. Sharia Filter is enabled but empty.")
            return

        try:
            with open(self.whitelist_path, mode='r') as f:
                lines = f.readlines()

            for line in lines:
                clean_line = line.strip().upper()
                if clean_line and clean_line != 'SYMBOL':
                    self.whitelist.add(clean_line)

            logger.info(f"Loaded {len(self.whitelist)} symbols into Sharia Whitelist.")
        except Exception as e:
            logger.error(f"Failed to load whitelist: {e}")

    def is_compliant(self, symbol: str) -> bool:
        """
        Checks if symbol is in whitelist.
        """
        if not self.enabled:
            return True

        if not symbol:
            logger.warning("Sharia Filter Check: Invalid Symbol")
            return False

        symbol_upper = symbol.strip().upper()
        if symbol_upper in self.whitelist:
            return True
        else:
            logger.warning(f"Sharia Filter Rejected: {symbol_upper} (Not in Whitelist)")
            return False

    def reload(self):
        """Reloads the whitelist without restarting."""
        self.whitelist.clear()
        self._load_whitelist()
