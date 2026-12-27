DEFAULT_CONFIG = {
    'transport': 'rtu',
    'port': '',
    'baudrate': 9600,
    'parity': 'N',
    'stopbits': 1,
    'bytesize': 8,
    'timeout': 1,
    'start_address': 1,
    'end_address': 247
}

TCP_DEFAULTS = {"transport": "tcp", "host": "127.0.0.1", "tcp_port": 502, "timeout": 1}


def target_label(config):
    if config.get("transport") == "tcp":
        host = config["host"]
        host = f"[{host}]" if ":" in host else host
        return f"TCP {host}:{config['tcp_port']}"
    return f"RTU {config.get('port', '')}"


def connection_description(config):
    text = target_label(config)
    if config.get("transport", "rtu") == "rtu":
        text += f" • {config['baudrate']} baud • {config['bytesize']}{config['parity']}{config['stopbits']}"
    return f"{text} • Timeout {config['timeout']:g}s"
