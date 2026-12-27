from zipfile import ZipFile

from scripts import build_portable


def test_portable_documents(tmp_path):
    program = tmp_path / "ModbusScanner.exe"
    program.write_bytes(b"example")
    target = tmp_path / "portable.zip"
    build_portable._zip_portable(program, target)
    with ZipFile(target) as archive:
        assert archive.read(program.name) == program.read_bytes()
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt", "packaging/README.txt"):
            document = build_portable.ROOT / name
            assert archive.read(document.name) == document.read_bytes()


def test_reference_build_notices():
    notices = (build_portable.ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    for attribution in (
        "2011 Galen Collins", "2001-2020 Chris Liechti", "2010-2024 Benjamin Peterson",
        "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2", "Additional Conditions for this Windows binary build",
        "Scriptics Corporation", "OpenSSL License", "Original SSLeay License",
        "Expat maintainers", "Anthony Green", "Jean-loup Gailly", "Stefan Krah",
        "Bootloader Exception", "Apache License",
    ):
        assert attribution in notices
