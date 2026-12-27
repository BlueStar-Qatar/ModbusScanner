# Modbus Scanner 2.0.0

> **Field-use disclaimer**
>
> Modbus Scanner is an open-source Modbus testing tool developed for field use. It is not part of Blue Star’s product or service portfolio.

Modbus Scanner is a read-only desktop tool for checking which unit IDs respond on a **Modbus RTU** serial loop or **Modbus TCP** connection. Use it to check a newly commissioned loop, troubleshoot a missing device, or monitor a register while comparing it with the device display.

The scanner queries one serial port or one TCP endpoint at a time. A TCP scan varies the Modbus unit ID at the host and port you enter. It does not search a network for hosts or open ports. The application sends read requests only.

[Quick start](#quick-start) · [RTU setup](#modbus-rtu) · [TCP setup](#modbus-tcp) · [Reading values](#read-and-monitor-values) · [Troubleshooting](#troubleshooting) · [Development](#development-and-packaging) · [Version history](#version-history) · [Credits](#credits) · [Licenses](#license-and-trademarks) · [Release notes](CHANGELOG.md)

## Authorized use and field safety

Use the scanner only on equipment and networks you have permission to test. Confirm the connection, unit IDs and polling interval with the site operator before starting. Even read-only requests add traffic and can disrupt sensitive equipment. Test offline first where possible and follow the site's operating procedures. Never rely on the scanner for safety-critical monitoring or control.

**Protect site data.** The scanner saves a local text report automatically. Profiles and reports can reveal hostnames, IP addresses, equipment IDs and register values. Review and redact reports and screenshots before sharing them.

## Quick start

1. Extract the Windows portable ZIP and open `ModbusScanner.exe`. The executable includes Python and Tk. To use a source checkout, see [Run from source](#run-from-source).
2. Open **Settings** and select **Modbus RTU** or **Modbus TCP**. Enter the connection details for your equipment.
3. Set **First unit ID** and **Last unit ID**. Use the same number in both fields to check one device.
4. Choose a **Probe** function, register and count. Start with a register documented as readable on the device.
5. Click **Start Scan**. In **Results**, double-click a row for details or choose **Show Log** for the full scan record.
6. To monitor a known device, open **Read**, enter its unit ID and address, then click **Read Once**. A scan is optional.

Use **Stop** or `Esc` to end an operation. Scan, one-time read and polling share the connection settings. Only one operation can run at a time.

## Configure a connection

### Modbus RTU

![RTU settings in the light theme with COM7 selected and units 1 to 12](screenshot.png)

Connect your serial or USB-to-RS-485 adapter. On first use, the application selects an available port. Check the port name before starting. After connecting or replacing an adapter, click **Refresh**. If a saved port is unavailable, reconnect it or select another port explicitly.

| Setting   | Available values or behavior                          |
| --------- | ----------------------------------------------------- |
| Port      | Serial ports detected by the operating system         |
| Baudrate  | 1200, 2400, 4800, 9600, 19200, 38400, 57600 or 115200 |
| Parity    | None, even or odd                                     |
| Stop bits | 1 or 2                                                |
| Byte size | 8 data bits                                           |
| Timeout   | 0.5, 1, 2, 3, 4, 5 or 10 seconds                      |

**Example RTU loop** — For devices configured for 9600 baud, 8 data bits, no parity and 1 stop bit, select the adapter and match those settings. Set the range to 1–12, select **Holding Register (0x03)**, register 0 and count 1. With a one-second timeout, twelve silent units take about twelve seconds plus communication overhead. Use the equipment's serial settings if they differ from this example.

### Modbus TCP

![TCP settings in the dark theme with one gateway and port 502](screenshot-1.png)

Enter a single **Host or IP** and a **TCP port** from 1 to 65535. The defaults are `127.0.0.1` and `502`. The loopback address points to the computer running the scanner. Replace it with your device or gateway address for field use. Enter the port separately and omit URL prefixes.

**Example TCP gateway** — Enter your gateway hostname in place of `gateway.example`, use port `502`, and select unit IDs 1–12. Choose **Input Register (0x04)** if those units expose a readable input register at the selected offset. Each request goes to the same gateway.

Some direct TCP devices accept multiple unit IDs. The **Found** count measures responding IDs. It cannot establish how many physical devices are connected.

## Choose a probe and interpret results

Both transports support unit IDs **1–247**, inclusive. A scan probes holding registers (`0x03`) or input registers (`0x04`). The default is one holding register at offset 0.

**Register addresses are zero-based.** If a manual identifies the first holding register as 40001 under the one-based 4xxxx convention, select holding registers and enter 0. If the manual already lists protocol offsets, enter those offsets directly. Check the manufacturer's table before converting an address.

| Status      | Meaning                                                               | What to check                                                              |
| ----------- | --------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Responded   | The reply matches the requested function and data count.              | Review the returned registers and response time.                           |
| Exception   | The unit replied with a Modbus exception. It counts toward **Found**. | Inspect the exception detail and check the function, offset and count.     |
| No response | No usable reply arrived before the request timed out.                 | Check the target, communication settings and timeout.                      |
| Error       | The application detected a communication failure or an invalid reply. | Open the row details and log. A connection failure can end the scan early. |

The progress bar counts completed attempts. The ETA uses the elapsed time per completed attempt. The final status displays the outcome, duration and counts. **Found** includes successful replies and exceptions. A cancelled scan retains completed rows.

## Read and monitor values

The **Read** tab uses the connection selected in **Settings**. Enter a **Unit ID**, choose a function, and set the starting address and count. The first and last requested addresses must both fit in 0–65535.

| Function          | Code   | Count per request | Display                                  |
| ----------------- | ------ | ----------------- | ---------------------------------------- |
| Coils             | `0x01` | 1–2000 bits       | True/False or 0/1                        |
| Discrete inputs   | `0x02` | 1–2000 bits       | True/False or 0/1                        |
| Holding registers | `0x03` | 1–125 registers   | Raw hexadecimal words and decoded values |
| Input registers   | `0x04` | 1–125 registers   | Raw hexadecimal words and decoded values |

### Decode registers

**Count** is the number of 16-bit registers to request. It must be a multiple of the number of registers used by the chosen data type.

| Data type                | Registers per value | Count for two values |
| ------------------------ | ------------------: | -------------------: |
| UInt16 or Int16          |                   1 |                    2 |
| UInt32, Int32 or Float32 |                   2 |                    4 |
| Float64                  |                   4 |                    8 |

**Byte order** controls the order of the two bytes within each register. **Word order** controls the order of registers within a multi-register value. Both default to Big. The raw column preserves the original words. Apply any engineering-unit scaling from the device manual separately.

**Example TCP read** — With the gateway selected, choose unit 7, **Holding Registers (0x03)**, start register 10, count 2 and **Float32**. Choose the byte and word order from the device map. Click **Read Once**. The row at address 10 represents registers 10 and 11 together.

### Polling and stale data

Set **Poll every (sec)** to at least `0.1`, then click **Start Poll**. The application keeps one connection open and waits the selected interval after each request. Response time adds to the interval between samples.

- Successful samples update the table and show a timestamp and response time.
- A failed read clears the displayed values. If a previous sample succeeded, the status identifies its time.
- Polling retries individual read errors. After a lost connection, it attempts to reconnect. A failed reconnect ends the session.
- Click **Stop** before changing targets. A stopped sample is no longer live. Changing the source or decoding fields clears the previous table.

## Profiles, preferences and reports

### Save a configuration

On **Settings**, type a new name in **Profile** and click **Save**. A named profile stores connection settings, the unit range and the probe. Select it to reapply those settings. Saving under an existing name updates that preset. **Delete** asks for confirmation.

**Default** and **Last used** are reserved. On startup, the scanner restores the last active settings and the read controls separately. It does not restart polling. Profiles from version 1 are interpreted as RTU profiles.

Open **Preferences** to switch between light and dark mode. The application stores preferences in `~/.modbus_scanner/preferences.json`, where `~` means the current user's home directory. Damaged preferences are backed up beside the original before recovery. If recovery cannot preserve the original, saving is disabled.

### Export scan results

The application automatically saves a timestamped TXT log when a scan ends, including a partial scan stopped by the operator. It uses the `Documents` directory under the user's home directory when present, otherwise the home directory. Open **Show Log** to see the saved path. A numeric suffix protects reports created in the same second.

Use **Results → Save As…** and choose a filename with the desired extension.

| Format | Contents                                                                                             |
| ------ | ---------------------------------------------------------------------------------------------------- |
| TXT    | Human-readable connection, probe, result and status log                                              |
| CSV    | One row per attempted unit with status, response time, details, configuration, timestamp and outcome |
| JSON   | Configuration, timestamp, outcome, summary, structured result rows and log                           |

Saving during a scan captures a snapshot with the results available at that point. The export controls apply to **Results**. Polling updates the current **Read** table without recording a time series.

## Keyboard shortcuts

| Keys             | Action                             |
| ---------------- | ---------------------------------- |
| `Ctrl+Enter`     | Start scan                         |
| `Esc`            | Stop the active scan, read or poll |
| `F5` or `Ctrl+R` | Read once                          |
| `Ctrl+P`         | Start polling                      |
| `Ctrl+S`         | Save scan results                  |
| `Ctrl+L`         | Show or hide the results log       |
| `Ctrl+T`         | Toggle dark mode                   |

## Troubleshooting

| Symptom                                             | Suggested checks                                                                                                                   |
| --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Missing or unavailable serial port                  | Check the adapter and driver, then click **Refresh**. Verify that another application does not have the port open.                 |
| All RTU units time out                              | Confirm the adapter, baud rate, parity, stop bits and unit IDs. Check the RS-485 connections against the equipment documentation.  |
| TCP hostname lookup fails                           | Verify the hostname and DNS configuration, or use the device's known IP address.                                                   |
| TCP connection refused                              | Confirm the configured port and whether the device accepts Modbus TCP connections.                                                 |
| TCP connection times out or the host is unreachable | Check the route to the selected endpoint and the network's permitted connections.                                                  |
| A gateway responds but individual units do not      | Check the gateway's unit mapping, downstream serial settings and timeout.                                                          |
| Illegal function or address                         | Verify the register table, zero-based offset and number of registers requested.                                                    |
| Unexpected numeric values                           | Compare the raw words with the register map. Check signedness, data type, byte order, word order and scaling.                      |
| Settings or reports cannot be saved                 | Read the error message and check write access to the indicated location. Use **Save As…** to select a writable report destination. |

## Run from source

Python **3.10** is the tested development and Windows packaging environment. The application uses Tkinter and themed ttk widgets. Install Tk support if your Python distribution omits it. Some Linux distributions provide it as `python3-tk`.

```sh
git clone https://github.com/BlueStar-Qatar/ModbusScanner.git
cd ModbusScanner
```

On Windows, run these commands in PowerShell.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe modbus_scanner_app.py
```

On Linux or macOS, use a shell with Python 3.10 available.

```sh
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python modbus_scanner_app.py
```

The runtime pins PyModbus 2.5.3 and pySerial 3.5. Both are installed for the combined application. RTU uses pySerial for communication and port discovery. TCP uses the host, port and timeout. Tk displays the embedded PNG directly. Version 2 requires neither Pillow nor ttkbootstrap.

## Development and packaging

Use the virtual environment's Python for the following commands. The pinned PyInstaller 5.0.1 build requires a Python version below 3.11.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/build_portable.py
```

Build on the target operating system. The Windows build includes the application icon, version metadata and Tk runtime. Open **About → Licenses and notices** to read the license texts offline, even if the executable has been moved.

| Output                   | Location                                   |
| ------------------------ | ------------------------------------------ |
| Windows executable       | `dist/2.0.0/ModbusScanner.exe`             |
| Windows portable archive | `release/ModbusScanner-2.0.0-portable.zip` |
| Optional source snapshot | `release/ModbusScanner-2.0.0-source.zip`   |

The build script accepts `--no-zip` to skip the archive and `--no-clean` to reuse its cache. For the combined lint, test, build and archive checks, run `python scripts/verify_release.py --build --snapshot`. This verification command keeps its temporary files and test preferences under `build/verification`.

Distribute the portable ZIP with its `README.txt`, `LICENSE` and `THIRD_PARTY_NOTICES.txt`. Before distributing a build made with a different runtime, dependency set or toolchain, check the bundled files against the notices and update the texts for the versions you ship. The reference notices cover the Windows build.

Tests use simulated serial traffic and a local TCP server. The GUI tests use a hidden Tk window. On headless Linux, run `xvfb-run -a python -m pytest` to include them. The Windows release check inspects the packaged modules, version, icon and Tk resources, then starts and closes the executable with `--smoke-test`. Physical adapters and gateways still need field verification.

### Code map

| Files                                                          | Responsibility                                                         |
| -------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `modbus_scanner_app.py`, `modbus_ui.py`, `modbus_theme.py`     | Main window, controls, events and native themes                        |
| `modbus_client.py`, `modbus_scanner.py`, `modbus_operation.py` | Client creation, scans, reads, polling, worker queues and cancellation |
| `modbus_config.py`, `modbus_validation.py`, `modbus_decode.py` | Defaults, input validation and register decoding                       |
| `modbus_prefs.py`, `modbus_profiles.py`                        | Settings storage, recovery and profile selection                       |
| `modbus_export.py`, `modbus_helpers.py`                        | Report formatting, file handling and tab navigation                    |
| `modbus_logo.py`, `modbus_version.py`, `packaging/app.ico`     | Embedded logo, version information and executable icon                 |
| `scripts/`, `tests/`, `.github/workflows/`                     | Build and verification scripts, regression tests and CI                |

## Version history

| Version | Highlights |
| ------- | ---------- |
| **2.0.0** | Added Modbus TCP scanning, reads and polling on a single host and port. Preserved existing RTU profiles and switched to native Tk for themes and the logo, removing the Pillow and ttkbootstrap dependencies. |
| **1.4.0** | Expanded automated tests for RTU communication and the desktop interface. Fixed the Windows icon and separated portable builds by version. |
| **1.3.0** | Restored the last-used settings without changing named profiles. Improved scan time estimates, backed up damaged preferences and added connection details to exports. |
| **1.2.0** | Reused one connection per polling session and added automatic reconnection. Added checks for address ranges, register counts and polling intervals. |
| **1.1.1** | Improved serial port selection and warnings for missing adapters. Added reply validation and cleared stale values after failed reads. |
| **1.1.0** | Added live reads, polling, register decoding, saved profiles, light and dark themes, and CSV and JSON exports. |
| **0.1.0** | Introduced serial RTU scanning with configurable unit ID ranges, live progress, a stop control and text reports. |

See the [release notes](CHANGELOG.md) for details on changes since version 1.1.0.

## Credits

I created Modbus Scanner to check communication across a serial loop with a portable field tool. The original PyModbus wrapper and subsequent UI work were developed with assistance from GPT-4o and GPT-5.2. V2.0 with TCP support was developed with assistance from GPT-6.3 Astra.

**Author and contact** — Shan M, shan [at] bluestarqatar [dot] com

| Project | Contribution |
| ------- | ------------ |
| [Python](https://www.python.org/) and [Tcl/Tk](https://www.tcl.tk/) | Application runtime, desktop interface and themes |
| [PyModbus](https://pypi.org/project/pymodbus/2.5.3/) | Modbus RTU and TCP communication |
| [pySerial](https://pyserial.readthedocs.io/) | Serial port discovery and communication |
| [six](https://pypi.org/project/six/) | Compatibility utilities used by PyModbus |
| [PyInstaller](https://pyinstaller.org/) | Portable executable and runtime hooks |
| [pytest](https://pytest.org/) and [Flake8](https://flake8.pycqa.org/) | Automated tests and code checks during development |

## License and trademarks

Modbus Scanner is distributed under the [MIT License](LICENSE). It comes without warranty. See the license for the copyright notice, permissions and limitation of liability.

Bundled components retain their own licenses. The [third-party notices](THIRD_PARTY_NOTICES.txt) include the license texts, copyright notices and acknowledgements for the Windows build. The [portable guide](packaging/README.txt) covers field use and redistribution.

Modbus® is a registered trademark of Schneider Electric USA, Inc. The name identifies the protocol supported by this tool. No affiliation, certification or endorsement by Schneider Electric or the Modbus Organization is implied.
