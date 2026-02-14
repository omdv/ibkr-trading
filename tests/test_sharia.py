import sys
sys.path.append('app')
from core.sharia import ShariaFilter
import os

def test_sharia():
    # Setup test file
    with open("data/test_whitelist.csv", "w") as f:
        f.write("symbol\nSPY\nQQQ\n")

    sf = ShariaFilter(whitelist_path="data/test_whitelist.csv")

    assert sf.is_compliant("SPY") == True
    assert sf.is_compliant("QQQ") == True
    assert sf.is_compliant("spy") == True # Case insensitive
    assert sf.is_compliant("AAPL") == False

    # Reload
    with open("data/test_whitelist.csv", "w") as f:
        f.write("symbol\nSPY\nQQQ\nAAPL\n")
    sf.reload()
    assert sf.is_compliant("AAPL") == True

    print("Sharia Filter Tests PASSED")
    os.remove("data/test_whitelist.csv")

if __name__ == "__main__":
    test_sharia()
