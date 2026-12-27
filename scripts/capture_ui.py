"""Render the scanner's own client area with fixed demo settings on Windows."""
import ctypes as ct
from ctypes import wintypes as win
import struct
from types import SimpleNamespace
from unittest.mock import patch
import zlib

from verify_release import WORK, configure


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def render(window, path):
    # Print only this Tk window into an in-memory bitmap. No display capture.
    user, gdi = ct.windll.user32, ct.windll.gdi32
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = win.HDC
    gdi.CreateCompatibleBitmap.restype = gdi.SelectObject.restype = win.HANDLE
    hwnd = win.HWND(window.winfo_id())
    width, height = window.winfo_width(), window.winfo_height()
    dc = win.HDC(user.GetDC(hwnd))
    memory = win.HDC(gdi.CreateCompatibleDC(dc))
    bitmap = win.HANDLE(gdi.CreateCompatibleBitmap(dc, width, height))
    old = win.HANDLE(gdi.SelectObject(memory, bitmap))
    try:
        if not user.PrintWindow(hwnd, memory, 3):
            raise RuntimeError("Cannot render the scanner window")
        gdi.SelectObject(memory, old)
        info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        pixels = ct.create_string_buffer(width * height * 4)
        if not gdi.GetDIBits(memory, bitmap, 0, height, pixels, ct.create_string_buffer(info), 0):
            raise RuntimeError("Cannot read scanner window bitmap")
        rows = bytearray()
        for y in range(height):
            row = pixels[y * width * 4:(y + 1) * width * 4]
            rgb = bytearray(width * 3)
            rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
            rows.extend(b"\x00" + rgb)
        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                         chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))
        print(path, width, height, path.stat().st_size)
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(hwnd, dc)


def main():
    configure()
    import modbus_scanner_app as gui
    from modbus_prefs import PreferencesStore

    root = gui.create_root()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-alpha", 0.0)
    demo = PreferencesStore(WORK / "demo.json")
    with patch.object(gui, "PreferencesStore", return_value=demo), \
            patch("serial.tools.list_ports.comports", return_value=[SimpleNamespace(device="COM7")]):
        app = gui.ModbusScannerApp(root)
        root.deiconify()
        for transport, theme in (("rtu", "light"), ("tcp", "dark")):
            config = dict(transport=transport, start_address=1, end_address=12,
                          probe_method="holding_registers", probe_register=0, probe_count=1)
            if transport == "tcp":
                config.update(host="gateway.example", tcp_port=502)
            app.set_scan_config(config)
            app.apply_theme(theme)
            root.update()
            app._update_header_wraplength()
            root.update()
            render(root, WORK / f"preview-{transport}.png")
        root.destroy()


if __name__ == "__main__":
    main()
