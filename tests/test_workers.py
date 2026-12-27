from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymodbus.exceptions import ModbusIOException

import modbus_scanner as worker
from modbus_config import DEFAULT_CONFIG

SCAN = dict(DEFAULT_CONFIG, port="COM7", end_address=1)
READ = dict(SCAN, unit_id=1, read_address=0, read_count=2, read_type="holding_registers")


def reply(code=3, unit=1, **kwargs):
    return SimpleNamespace(unit_id=unit, function_code=code, **kwargs)


@pytest.fixture
def client(monkeypatch):
    device = Mock()
    device.connect.return_value = True
    device.read_holding_registers.return_value = reply(registers=[42])
    monkeypatch.setattr(worker, "create_client", lambda config: device)
    return device


def run(scan=True, stop=None, **kwargs):
    events = []
    fn = worker.start_modbus_scan if scan else worker.read_modbus_registers
    fn(dict(SCAN if scan else READ, **kwargs), stop or Event(), events.append)
    assert len([e for e in events if e["type"].endswith("done")]) == 1
    return events


@pytest.mark.parametrize("response", [
    reply(4, registers=[1, 2]), reply(3, 2, registers=[1, 2]), reply(registers=[1]),
    reply(registers=[1, 2, 3]), reply(0x84, exception_code=2),
])
def test_invalid_replies(client, response):
    client.read_holding_registers.return_value = response
    assert run(probe_count=2)[-2]["status"] == "error"
    assert run(False)[-1]["outcome"] == "failed"


def test_bits(client):
    client.read_coils.return_value = reply(1, bits=[True] * 8)
    assert run(False, read_type="coils", read_count=10)[-1]["outcome"] == "failed"
    assert run(False, read_type="coils")[-2]["bits"] == [True, True]


def test_summary(client):
    client.read_holding_registers.side_effect = [
        reply(registers=[1]), reply(0x83, 2, exception_code=2), None, ModbusIOException("adapter disconnected"),
    ]
    events = run(end_address=5)
    assert events[-1]["summary"] == dict(responded=1, responded_exception=1, no_response=1, errors=1)
    assert "adapter disconnected" in events[-2]["message"]
    assert events[-1]["outcome"] == "failed"


@pytest.mark.parametrize("scan", [True, False])
@pytest.mark.parametrize("stage", ["create", "connect", "close"])
def test_lifecycle(monkeypatch, client, scan, stage):
    if stage == "create":
        monkeypatch.setattr(worker, "create_client", Mock(side_effect=ValueError("configuration")))
    else:
        getattr(client, stage).side_effect = OSError(stage)
    events = run(scan)
    assert events[-1]["outcome"] == "failed"
    assert events[-2]["type"].endswith("error")
    assert client.close.call_count == int(stage != "create")


@pytest.mark.parametrize("scan", [True, False])
def test_cancel_during_final_request(client, scan):
    stop = Event()

    def interrupted(*args, **kwargs):
        stop.set()
        raise OSError("cancelled")

    client.read_holding_registers.side_effect = interrupted
    events = run(scan, stop)
    assert events[-1]["outcome"] == "cancelled"
    assert not any(e["type"].endswith(("error", "result")) for e in events)
    client.close.assert_called_once()


@pytest.mark.parametrize("drop", [True, False])
def test_poll_reuses_session_and_recovers(client, drop):
    stop = Event()
    events = []
    responses = [reply(registers=[33, 44])] * 2
    if drop:
        responses.insert(1, OSError("disconnected"))
    client.read_holding_registers.side_effect = responses

    def accept(event):
        events.append(event)
        if event["type"] == "read_result" and sum(e["type"] == "read_result" for e in events) == 2:
            stop.set()

    worker.read_modbus_registers(dict(READ, poll_interval_sec=0.1), stop, accept)
    assert events[-1]["outcome"] == "cancelled"
    assert client.connect.call_count == client.close.call_count == (2 if drop else 1)
    assert sum(e["type"] == "read_error" for e in events) == int(drop)


def test_persistent_poll_failure_exits(client):
    client.read_holding_registers.side_effect = OSError("disconnect")
    assert run(False, poll_interval_sec=0.1)[-1]["outcome"] == "failed"
    assert client.connect.call_count == 2


def test_stop_before_connect(client):
    stop = Event()
    stop.set()
    assert run(stop=stop)[-1]["outcome"] == "cancelled"
    client.connect.assert_not_called()


@pytest.mark.parametrize("transport", ["rtu", "tcp"])
def test_cancel_middle_of_scan(client, transport):
    stop = Event()
    config = dict(SCAN, transport=transport, host="localhost", tcp_port=502, end_address=3)
    events = []

    def receive(event):
        events.append(event)
        if event["type"] == "progress" and event["address"] == 2:
            assert event["current"] == 1
            stop.set()
        if event["type"] == "done":
            client.close.assert_called_once()

    worker.start_modbus_scan(config, stop, receive)
    client.read_holding_registers.assert_called_once()
    assert events[-1]["outcome"] == "cancelled"
    assert events[-1]["summary"] == dict(responded=1, responded_exception=0, no_response=0, errors=0)


def test_failed_poll_connection_does_not_retry(client):
    client.connect.return_value = False
    events = run(False, poll_interval_sec=0.1)
    assert events[-1]["outcome"] == "failed" and "COM7" in events[-2]["message"]
    client.connect.assert_called_once()
