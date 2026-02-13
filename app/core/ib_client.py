import datetime as dt
import asyncio
from loguru import logger
from ib_async import IB, util
from settings import Settings

class IBClient:
    """
    Core IB Client Wrapper for robust connection handling and error management.
    """
    def __init__(self, settings: Settings, mocked: bool = False):
        self.settings = settings
        self.mocked = mocked
        self.ib = IB()
        self.connected = False
        self._shutdown_event = asyncio.Event()

    async def connect(self):
        """
        Connects to IB Gateway/TWS with retry logic.
        """
        while not self._shutdown_event.is_set():
            try:
                if not self.ib.isConnected():
                    logger.info("Connecting to IB Gateway on {}:{}...",
                                self.settings.ib_gateway_host,
                                self.settings.ib_gateway_port)

                    await self.ib.connectAsync(
                        host=self.settings.ib_gateway_host,
                        port=int(self.settings.ib_gateway_port),
                        clientId=int(dt.datetime.now(dt.UTC).strftime("%H%M")), # Unique ID based on time
                        timeout=10,
                        readonly=False # We need to trade
                    )
                    self.connected = True
                    logger.info("Successfully connected to IB.")

                    # Register callbacks here if needed
                    self.ib.errorEvent += self._on_error
                    self.ib.disconnectedEvent += self._on_disconnect

                await asyncio.sleep(1) # maintain loop

            except Exception as e:
                logger.error(f"Connection failed: {e}. Retrying in 5 seconds...")
                await asyncio.sleep(5)

    def _on_error(self, reqId, errorCode, errorString, contract):
        """
        Handle IB Errors.
        """
        logger.error(f"IB Error {errorCode}: {errorString} (ReqId: {reqId})")

    def _on_disconnect(self):
        """
        Handle disconnection.
        """
        self.connected = False
        logger.warning("Disconnected from IB. Attempting to reconnect...")

    async def disconnect(self):
        """
        Graceful shutdown.
        """
        self._shutdown_event.set()
        if self.ib.isConnected():
            self.ib.disconnect()
        logger.info("IB Client disconnected.")

    def run(self):
        """
        Starts the asyncio event loop for the client.
        """
        try:
            util.run(self.connect())
        except KeyboardInterrupt:
            util.run(self.disconnect())
