"""
UTAH CONTAINER ENGINE - ASYNCHRONOUS NETWORK BRIDGE
System: Production-Grade Enterprise Architecture
"""

import asyncio
import logging
from typing import Dict, List, Optional

logging.basicConfig(
    level=logging.INFO, format="[UTAH_NETWORK] %(levelname)s: %(message)s"
)


class UtahNetworkBridge:
    def __init__(
        self, host_port: int, sandbox_port: int, sandbox_ip: str = "127.0.0.1"
    ):
        self.host_port = host_port
        self.sandbox_port = sandbox_port
        self.sandbox_ip = sandbox_ip
        self._server: Optional[asyncio.Server] = None

    async def _relay_traffic(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Moves data instantly between the host gate and the sandbox."""
        try:
            while True:
                data = await reader.read(8192)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except ConnectionResetError:
            pass
        finally:
            writer.close()
            await writer.wait_closed()

    async def _handle_client_connection(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Accepts outside traffic and bridges it to the isolated application."""
        try:
            sandbox_reader, sandbox_writer = await asyncio.open_connection(
                self.sandbox_ip, self.sandbox_port
            )

            asyncio.create_task(self._relay_traffic(client_reader, sandbox_writer))
            asyncio.create_task(self._relay_traffic(sandbox_reader, client_writer))

        except Exception as error:
            logging.error(
                f"Routing failure on port {self.host_port} -> {self.sandbox_port}: {str(error)}"
            )
            client_writer.close()
            await client_writer.wait_closed()

    async def establish_bridge(self) -> None:
        """Opens the host gate and relays traffic to the sandbox."""
        self._server = await asyncio.start_server(
            self._handle_client_connection, "0.0.0.0", self.host_port
        )

        logging.info(
            f"Direct Bridge Established: Host Port {self.host_port} ===> "
            f"Sandbox {self.sandbox_ip}:{self.sandbox_port}"
        )

        async with self._server:
            await self._server.serve_forever()

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None


class UtahNetworkBridgeManager:
    """Manages multiple host-to-sandbox bridges for a runtime profile."""

    def __init__(self, sandbox_ip: str = "127.0.0.1"):
        self.sandbox_ip = sandbox_ip
        self._bridges: List[UtahNetworkBridge] = []
        self._tasks: List[asyncio.Task] = []

    async def start_bridges(self, port_mappings: Dict[int, int]) -> None:
        for host_port, sandbox_port in port_mappings.items():
            bridge = UtahNetworkBridge(host_port, sandbox_port, self.sandbox_ip)
            self._bridges.append(bridge)
            self._tasks.append(asyncio.create_task(bridge.establish_bridge()))

        if self._tasks:
            await asyncio.gather(*self._tasks)

    async def stop_bridges(self) -> None:
        for bridge in self._bridges:
            await bridge.close()
        for task in self._tasks:
            task.cancel()
        self._bridges.clear()
        self._tasks.clear()


async def run_bridges_for_spec(
    port_mappings: Dict[int, int], sandbox_ip: str = "127.0.0.1"
) -> None:
    manager = UtahNetworkBridgeManager(sandbox_ip)
    await manager.start_bridges(port_mappings)


def launch_bridge(host_port: int, sandbox_port: int, sandbox_ip: str = "127.0.0.1") -> None:
    bridge = UtahNetworkBridge(host_port, sandbox_port, sandbox_ip)
    try:
        asyncio.run(bridge.establish_bridge())
    except KeyboardInterrupt:
        logging.info("Network bridge dismantled cleanly.")


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 3:
        print("Usage: python utah_network.py <host_port> <sandbox_port>")
        raise SystemExit(1)
    launch_bridge(int(sys.argv[1]), int(sys.argv[2]))
