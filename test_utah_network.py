import asyncio
import unittest

from utah_network import UtahNetworkBridge


async def _run_echo_server(port: int) -> asyncio.Server:
    async def echo_handler(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        data = await reader.read(8192)
        if data:
            writer.write(data)
            await writer.drain()
        writer.close()
        await writer.wait_closed()

    return await asyncio.start_server(echo_handler, "127.0.0.1", port)


class TestUtahNetworkBridge(unittest.TestCase):
    def test_relay_round_trip(self) -> None:
        async def scenario() -> None:
            sandbox_server = await _run_echo_server(0)
            sandbox_port = sandbox_server.sockets[0].getsockname()[1]

            with socket_for_free_port() as host_port:
                bridge = UtahNetworkBridge(host_port, sandbox_port)
                bridge_task = asyncio.create_task(bridge.establish_bridge())
                await asyncio.sleep(0.05)

                reader, writer = await asyncio.open_connection("127.0.0.1", host_port)
                payload = b"uce-direct-route"
                writer.write(payload)
                await writer.drain()
                response = await reader.read(len(payload))
                writer.close()
                await writer.wait_closed()

                self.assertEqual(response, payload)

                bridge_task.cancel()
                try:
                    await bridge_task
                except asyncio.CancelledError:
                    pass
                sandbox_server.close()
                await sandbox_server.wait_closed()

        asyncio.run(scenario())

    def test_bridge_rejects_when_sandbox_unreachable(self) -> None:
        async def scenario() -> None:
            with socket_for_free_port() as host_port:
                bridge = UtahNetworkBridge(host_port, 59999)
                bridge_task = asyncio.create_task(bridge.establish_bridge())
                await asyncio.sleep(0.05)

                try:
                    reader, writer = await asyncio.wait_for(
                        asyncio.open_connection("127.0.0.1", host_port), timeout=1.0
                    )
                    writer.close()
                    await writer.wait_closed()
                except (ConnectionRefusedError, asyncio.TimeoutError, OSError):
                    pass
                finally:
                    bridge_task.cancel()
                    try:
                        await bridge_task
                    except asyncio.CancelledError:
                        pass

        asyncio.run(scenario())


def socket_for_free_port():
    import socket

    class FreePort:
        def __enter__(self):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
            sock.close()
            return self.port

        def __exit__(self, *args):
            pass

    return FreePort()


if __name__ == "__main__":
    unittest.main()
