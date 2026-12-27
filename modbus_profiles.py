"""Profile management and preference binding for the scanner window."""
from tkinter import messagebox
from typing import Any, Dict

from modbus_config import DEFAULT_CONFIG
from modbus_validation import validate_read_fields, validate_scan


class ProfileMixin:
    def _save_preferences(self, *, explicit=False):
        try:
            self.prefs.save()
            return True
        except (OSError, ValueError) as exc:
            if explicit or not self._save_warning_shown:
                self._save_warning_shown = True
                messagebox.showerror("Preferences not saved", str(exc))
            return False

    def _default_scan_profile(self) -> Dict[str, Any]:
        return dict(DEFAULT_CONFIG, probe_method="holding_registers", probe_register=0, probe_count=1)

    @staticmethod
    def _profile_sort_key(name: str) -> tuple:
        if name == "Last used":
            return (0, "")
        if name == "Default":
            return (1, "")
        return (2, name.lower())

    def _refresh_profile_list(self) -> None:
        names = sorted(self.profiles.keys(), key=self._profile_sort_key)
        try:
            self.profile_combobox["values"] = names
        except Exception:
            pass

    def _on_profile_selected(self, _event=None) -> None:
        name = self.profile_combobox.get().strip()
        if name in self.profiles:
            self.set_scan_config(self.profiles[name])
            self.prefs.set_last_profile(name)

    def _change_profiles(self, profiles, selected):
        previous = self.prefs.data.copy()
        self.prefs.set_profiles(profiles)
        self.prefs.set_last_profile(selected)
        self.prefs.set_last_used_scan(profiles["Last used"])
        if not self._save_preferences(explicit=True):
            self.prefs.data = previous
            return
        self.profiles = profiles
        self._refresh_profile_list()
        self.profile_combobox.set(selected)
        self._on_profile_selected()

    def _on_save_profile(self) -> None:
        name = self.profile_combobox.get().strip()
        if not name or name in ("Default", "Last used"):
            messagebox.showerror("Profile name required", "Enter a name other than Default or Last used.")
            return
        try:
            config = self.get_scan_config()
        except ValueError as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return
        profiles = dict(self.profiles)
        profiles[name] = config
        profiles["Last used"] = dict(config)
        self._change_profiles(profiles, name)

    def _on_delete_profile(self) -> None:
        name = self.profile_combobox.get().strip()
        if name not in self.profiles or name in ("Default", "Last used"):
            messagebox.showinfo("Choose a saved profile", "Select a named profile to delete.")
            return
        if messagebox.askyesno("Delete Profile", f"Delete profile '{name}'?"):
            profiles = dict(self.profiles)
            del profiles[name]
            self._change_profiles(profiles, "Last used")

    def _remember_scan(self, config):
        self.profiles["Last used"] = dict(config)
        self.prefs.set_last_used_scan(config)
        self.prefs.set_profiles(self.profiles)

    def _persist_last_used_scan(self, config):
        self._remember_scan(config)
        self._save_preferences()

    def _persist_last_used_read(self, config, interval_sec=None):
        payload = dict(config)
        if interval_sec is not None:
            payload["poll_interval_sec"] = interval_sec
        else:
            try:
                payload.update(self.get_read_fields())
            except ValueError:
                pass
        self.prefs.set_last_used_read(payload)
        self._save_preferences()

    def _persist_current_ui_state(self):
        try:
            self._remember_scan(self.get_scan_config())
        except ValueError:
            pass
        try:
            self.prefs.set_last_used_read(dict(self.get_connection_config(), **self.get_read_fields()))
        except ValueError:
            pass
        self.prefs.set_theme(self.theme_mode)
        self._save_preferences()

    def _init_preferences(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._save_warning_shown = False
        self.theme_mode = self.prefs.get_theme("light")
        profiles = {"Default": self._default_scan_profile()}
        saved = self.prefs.get_profiles()
        invalid = "profiles" in self.prefs.data and not isinstance(self.prefs.data["profiles"], dict)
        for name, value in saved.items():
            try:
                if not name.strip() or not isinstance(value, dict):
                    raise ValueError("Malformed profile")
                validate_scan(value, allow_empty=True)
                profiles[name] = value
            except ValueError:
                invalid = True

        last = self.prefs.get_last_used_scan() or profiles.get("Last used", profiles["Default"])
        try:
            validate_scan(last, allow_empty=True)
        except ValueError:
            invalid = True
            last = profiles["Default"]
        profiles["Last used"] = dict(last)
        self.profiles = profiles
        self._refresh_profile_list()
        self.profile_combobox.set("Last used")
        self.set_scan_config(last)
        self.profile_combobox.bind("<<ComboboxSelected>>", self._on_profile_selected)
        self.profile_save_button.configure(command=self._on_save_profile)
        self.profile_delete_button.configure(command=self._on_delete_profile)

        read = self.prefs.get_last_used_read()
        if read:
            try:
                validate_read_fields(read)
                self.set_read_fields(read)
            except (ValueError, StopIteration, AttributeError):
                invalid = True
        if invalid:
            self.prefs.backup("Some settings were invalid and have been skipped.")
        if self.prefs.warning:
            messagebox.showwarning("Preferences recovery", self.prefs.warning)
