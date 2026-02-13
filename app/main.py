import sys
import asyncio
from loguru import logger
from dotenv import load_dotenv
from settings import Settings
from core.ib_client import IBClient
from core.execution import ExecutionHandler
from risk.manager import RiskManager
from logs.logger import TradeLogger

# Configure Loguru to stderr
logger.remove()
logger.add(sys.stderr, level="INFO")

def main():
    logger.info("Initializing Trading Bot (Phase 1)...")
    load_dotenv()
    try:
        settings = Settings()
    except Exception as e:
        logger.error(f"Failed to load settings: {e}")
        return

    # 1. Setup Logging
    try:
        trade_logger = TradeLogger(log_dir="logs")
    except Exception as e:
        logger.error(f"Failed to setup logger: {e}")
        return

    # 2. Setup Risk Manager
    risk_manager = RiskManager(settings)

    # 3. Setup IB Client
    client = IBClient(settings)

    # 4. Setup Execution Handler
    execution_handler = ExecutionHandler(client, risk_manager)

    # 5. Connect Logger to Client Events
    def on_exec_details(trade, fill):
        try:
            # Log execution
            trade_logger.log_execution(trade.contract, fill.execution, fill.commissionReport)

            # Update Risk Manager
            if fill.commissionReport and fill.commissionReport.realizedPNL != 1.7976931348623157e308:
                # IB uses MAX_DOUBLE for uninitialized values, but usually 0.0 for open.
                # However, realizedPNL is specifically populated on closing trades.
                pnl = fill.commissionReport.realizedPNL
                if pnl != 0.0:
                    risk_manager.update_trade_result(pnl)

        except Exception as e:
            logger.error(f"Error logging execution: {e}")

    client.ib.execDetailsEvent += on_exec_details

    # 6. Start Client Loop
    logger.info("Starting IB Client...")
    try:
        client.run()
    except KeyboardInterrupt:
        logger.info("Shutdown requested.")
        # client.disconnect() is handled inside run() usually or via signal handler,
        # but let's be explicit if run() returns or throws
        pass
    except Exception as e:
        logger.critical(f"Fatal error in main loop: {e}")

if __name__ == "__main__":
    main()
