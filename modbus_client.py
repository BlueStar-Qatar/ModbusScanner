"""Transport setup and interruption."""
import socket

from pymodbus.client.sync import ModbusSerialClient, ModbusTcpClient

from modbus_config import target_label
from modbus_validation import validate_connection


class TcpClient(ModbusTcpClient):
    """Keep the socket error that PyModbus 2.5 otherwise turns into False."""

    def connect(self):
        if self.socket is not None:
            return True
        try:
            self.socket = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except socket.gaierror as exc:
            raise LinkFailure(f"DNS lookup failed for {self.host}. Check the hostname. {exc}") from exc
        except ConnectionRefusedError as exc:
            raise LinkFailure(f"Connection refused by {self.host}:{self.port}. Check the TCP port. {exc}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise LinkFailure(f"Connection to {self.host}:{self.port} timed out. {exc}") from exc
        except OSError as exc:
            raise LinkFailure(f"Cannot reach {self.host}:{self.port}. Check the network route. {exc}") from exc
        return True


def create_client(config):
    validate_connection(config)
    if config.get("transport") == "tcp":
        return TcpClient(config["host"], port=config["tcp_port"], timeout=config["timeout"])
    return ModbusSerialClient(
        method="rtu", port=config["port"], baudrate=config["baudrate"], parity=config["parity"],
        stopbits=config["stopbits"], bytesize=config["bytesize"], timeout=config["timeout"],
        reset_socket=False,
    )


class LinkFailure(Exception):
    """A local transport failure is different from an individual unit timeout."""


def connect(client, config):
    if not client.connect():
        raise LinkFailure(f"Cannot open {target_label(config)}. Check availability, permissions and connection settings.")


def interrupt_client(client):
    """Wake a blocked read if supported. Only the worker closes the client."""
    stream = getattr(client, "socket", None)
    try:
        if isinstance(stream, socket.socket):
            stream.shutdown(socket.SHUT_RDWR)
        elif hasattr(stream, "cancel_read"):
            stream.cancel_read()
    except (OSError, AttributeError):
        # A simultaneous completion may have already released the handle.
        pass
