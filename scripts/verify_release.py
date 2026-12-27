"""Run release checks with local output, preferences, temporary files and caches."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "verification"
LICENSE_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.txt")
GUIDE = "packaging/README.txt"


def configure():
    os.chdir(ROOT)
    WORK.mkdir(parents=True, exist_ok=True)
    for key in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR", "XDG_CACHE_HOME"):
        os.environ[key] = str(WORK)
    os.environ.update(PYINSTALLER_CONFIG_DIR=str(WORK / "pyinstaller"), PYTHONDONTWRITEBYTECODE="1",
                      PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    runtime = WORK / "tk_runtime"
    if (runtime / "tcl" / "init.tcl").is_file() and (runtime / "tk" / "tk.tcl").is_file():
        os.environ.update(TCL_LIBRARY=str(runtime / "tcl"), TK_LIBRARY=str(runtime / "tk"))
    sys.path.insert(0, str(ROOT))


def run(*args):
    subprocess.run([sys.executable, "-B", *args], cwd=ROOT, check=True)


def verify_document(name, data):
    if not data.strip() or data != (ROOT / name).read_bytes():
        raise RuntimeError(f"Missing, empty or outdated release document: {name}")


def snapshot(version):
    archive = ROOT / "release" / f"ModbusScanner-{version}-source.zip"
    archive.parent.mkdir(exist_ok=True)
    patterns = ("*.py", *LICENSE_FILES, GUIDE, "README.md", "CHANGELOG.md", "requirements*.txt", "tests/*.py",
                "scripts/*.py", "packaging/app.ico", ".gitignore", ".github/workflows/*.yml", "*.png", "pytest.ini")
    with ZipFile(archive, "w", ZIP_DEFLATED) as output:
        for pattern in patterns:
            for path in sorted(ROOT.glob(pattern)):
                output.write(path, path.relative_to(ROOT))
    with ZipFile(archive) as source:
        assert source.testzip() is None
        for name in (*LICENSE_FILES, GUIDE, "README.md"):
            verify_document(name, source.read(name))
    print(archive)


def verify_windows_icon(exe):
    # PyInstaller splits the ICO directory and its frames into separate PE resources.
    icon = (ROOT / "packaging" / "app.ico").read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", icon)
    assert (reserved, kind) == (0, 1)
    expected = {}
    for index in range(count):
        width, height, size, offset = struct.unpack_from("<BB6xII", icon, 6 + 16 * index)
        assert width == height
        expected[width or 256] = icon[offset:offset + size]
    assert {16, 24, 32, 48, 64, 128, 256} <= expected.keys()

    resources = {entry.id: entry for entry in exe.DIRECTORY_ENTRY_RESOURCE.entries}
    assert 14 in resources  # RT_GROUP_ICON
    embedded = set()
    for entry in resources[3].directory.entries:  # RT_ICON
        data = entry.directory.entries[0].data.struct
        embedded.add(exe.get_data(data.OffsetToData, data.Size))
    assert embedded == set(expected.values()), "Packaged icon differs from packaging/app.ico"


def verify_executable(path, version):
    import marshal
    from PyInstaller.archive.readers import CArchiveReader
    from pefile import PE
    bundle = CArchiveReader(str(path))
    contents = set(bundle.contents())
    for name in LICENSE_FILES:
        verify_document(name, bundle.extract(name)[1])
    print("Verified embedded project license and third-party notices.")
    # The pinned PyInstaller 5 PYZ header stores the module table offset at byte 8.
    pyz = bundle.extract("PYZ-00.pyz")[1]
    assert pyz[:4] == b"PYZ\x00"
    modules = dict(marshal.loads(pyz[int.from_bytes(pyz[8:12], "big"):]))
    assert "modbus_client" in modules and "tkinter" in modules
    assert not any(module.split(".")[0] in {"PIL", "ttkbootstrap"} for module in modules)
    assert not any(name.startswith(("PIL", "ttkbootstrap")) for name in contents)
    print("Verified absence of Pillow and ttkbootstrap in the executable.")
    for name in ("tcl/init.tcl", "tk/tk.tcl", "tk/ttk/ttk.tcl"):
        if str(Path(name)) not in contents:
            raise RuntimeError(f"{path.name} is missing {name}")
    with PE(str(path)) as exe:
        info = exe.VS_FIXEDFILEINFO[0]
        file_version = (info.FileVersionMS >> 16, info.FileVersionMS & 65535, info.FileVersionLS >> 16)
        assert ".".join(map(str, file_version)) == version
        verify_windows_icon(exe)
    print("Verified packaged Tcl/Tk, version resource and icon.")
    subprocess.run([str(path), "--smoke-test"], cwd=WORK, check=True, timeout=30)
    print("Packaged window initialized and exited successfully.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--snapshot", action="store_true")
    parser.add_argument("--check-exe", action="store_true")
    args = parser.parse_args()
    configure()
    from modbus_version import APP_VERSION
    print(f"Verifying {APP_VERSION} in {ROOT}", flush=True)
    source = sorted(p.name for p in ROOT.glob("*.py")) + ["tests", "scripts"]
    run("-m", "flake8", "--select=E9,F63,F7,F82", "--statistics", *source)
    run("-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=short")
    if args.build:
        run("scripts/build_portable.py", "--no-clean")
    if args.build or args.check_exe:
        executable = "ModbusScanner.exe" if sys.platform == "win32" else "ModbusScanner"
        path = ROOT / "dist" / APP_VERSION / executable
        with ZipFile(ROOT / "release" / f"ModbusScanner-{APP_VERSION}-portable.zip") as archive:
            assert archive.testzip() is None
            assert archive.read(executable) == path.read_bytes()
            for name in LICENSE_FILES:
                verify_document(name, archive.read(name))
            verify_document(GUIDE, archive.read("README.txt"))
        print(f"Verified {path.name} and ZIP contents ({path.stat().st_size} bytes)")
        if sys.platform == "win32":
            verify_executable(path, APP_VERSION)
    if args.snapshot:
        snapshot(APP_VERSION)


if __name__ == "__main__":
    main()
