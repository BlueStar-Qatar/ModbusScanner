import pytest

from modbus_config import DEFAULT_CONFIG
from modbus_validation import validate_interval, validate_read, validate_scan


@pytest.mark.parametrize("fields", [
    dict(baudrate=0), dict(bytesize=7), dict(parity="X"), dict(stopbits=3), dict(timeout=float("nan")),
    dict(probe_count=126), dict(probe_register=65536), dict(probe_register=65535, probe_count=2),
    dict(start_address=0), dict(end_address=248), dict(start_address=5, end_address=2),
    dict(port=""), dict(port="loop://"), dict(probe_count=True), dict(timeout=float("inf")),
])
def test_invalid_scan(fields):
    config = dict(DEFAULT_CONFIG, port="COM1")
    with pytest.raises(ValueError):
        validate_scan(dict(config, **fields))


@pytest.mark.parametrize("kind,limit", [("coils", 2000), ("discrete_inputs", 2000),
                                        ("input_registers", 125), ("holding_registers", 125)])
def test_read_boundaries(kind, limit):
    config = dict(DEFAULT_CONFIG, port="COM1", read_address=65536 - limit, read_count=limit, unit_id=247, read_type=kind)
    validate_read(config)
    for fields in (dict(read_count=limit+1, read_address=0), dict(read_address=65537-limit),
                   dict(read_address=-1), dict(read_count=0), dict(unit_id=0)):
        with pytest.raises(ValueError):
            validate_read(dict(config, **fields))


@pytest.mark.parametrize("time", [float("inf"), float("nan"), -1, 0, 0.09])
def test_interval(time):
    with pytest.raises(ValueError):
        validate_interval(time)
    validate_interval(0.1)
