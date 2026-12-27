from __future__ import annotations

import json
import os
from tempfile import NamedTemporaryFile
from uuid import uuid4
from pathlib import Path
from typing import Any, Dict, Optional


def preferences_path() -> Path:
    return Path.home() / ".modbus_scanner" / "preferences.json"


class PreferencesStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or preferences_path()
        self.data: Dict[str, Any] = {}
        self.warning = ""
        self.read_only = False
        self.load()

    def load(self) -> Dict[str, Any]:
        self.data = {}
        self.warning = ""
        self.read_only = False
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return self.data
        except OSError as exc:
            self.read_only = True
            self.warning = f"Preferences could not be read. Saving is disabled. {exc}"
            return self.data
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Expected a settings object.")
            self.data = parsed
            # Configurations written before v2 always used the serial transport.
            saved = [parsed.get("last_used_scan"), parsed.get("last_used_read"), *self.get_profiles().values()]
            for config in saved:
                if isinstance(config, dict):
                    config.setdefault("transport", "rtu")
        except (ValueError, UnicodeError, RecursionError):
            self.backup("The preferences file was damaged. Defaults loaded.")
        return self.data

    def backup(self, reason):
        if self.read_only or self.warning:
            return
        backup = self.path.with_suffix(f".{uuid4().hex}.bak")
        try:
            contents = self.path.read_bytes()
            with backup.open("xb") as handle:
                handle.write(contents)
            self.warning = f"{reason} Original saved to {backup}"
        except OSError as exc:
            self.read_only = True
            self.warning = f"{reason} Saving disabled to preserve the original. {exc}"

    def save(self) -> Path:
        if self.read_only:
            raise OSError(self.warning)
        payload = json.dumps(self.data, indent=2, ensure_ascii=False, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
                tmp = Path(handle.name)
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(self.path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        return self.path

    def get_theme(self, default: str = "light") -> str:
        ui = self.data.get("ui")
        if isinstance(ui, dict):
            value = ui.get("theme")
            if value in ("light", "dark"):
                return str(value)
        return default

    def set_theme(self, mode: str) -> None:
        mode = "dark" if mode == "dark" else "light"
        ui = self.data.get("ui")
        if not isinstance(ui, dict):
            ui = {}
            self.data["ui"] = ui
        ui["theme"] = mode

    def get_profiles(self) -> Dict[str, Any]:
        profiles = self.data.get("profiles")
        return profiles if isinstance(profiles, dict) else {}

    def set_profiles(self, profiles: Dict[str, Any]) -> None:
        self.data["profiles"] = profiles

    def get_last_profile(self, default: str = "Default") -> str:
        value = self.data.get("last_profile")
        return str(value) if value else default

    def set_last_profile(self, name: str) -> None:
        self.data["last_profile"] = str(name)

    def get_last_used_scan(self) -> Optional[Dict[str, Any]]:
        value = self.data.get("last_used_scan")
        return value if isinstance(value, dict) else None

    def set_last_used_scan(self, config: Dict[str, Any]) -> None:
        self.data["last_used_scan"] = dict(config)

    def get_last_used_read(self) -> Optional[Dict[str, Any]]:
        value = self.data.get("last_used_read")
        return value if isinstance(value, dict) else None

    def set_last_used_read(self, config: Dict[str, Any]) -> None:
        self.data["last_used_read"] = dict(config)
