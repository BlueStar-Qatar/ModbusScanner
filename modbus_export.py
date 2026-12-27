"""File format and Save As handling for scan reports."""
import csv
import json
from pathlib import Path
from tkinter import filedialog, messagebox

from modbus_helpers import auto_save, write_text_file


class ExportMixin:
    def _results_text(self) -> str:
        if not self.scan_lines:
            return ""
        return "\n".join(self.scan_lines) + "\n"

    def _auto_save_results(self) -> None:
        text = self._results_text()
        if not text.strip():
            return

        try:
            path = auto_save(text)
            self._append_line(f"Auto-saved results to {path}")
        except Exception as exc:
            messagebox.showerror("Save Failed", f"Failed to save results: {exc}")

    def save_results_as(self) -> None:
        if not self.scan_lines:
            messagebox.showinfo("No Results", "There are no results to save yet.")
            return

        file_path = filedialog.asksaveasfilename(
            title="Save Results As",
            defaultextension=".txt",
            filetypes=[
                ("Text files", "*.txt"),
                ("CSV files", "*.csv"),
                ("JSON files", "*.json"),
                ("All files", "*.*"),
            ],
        )
        if not file_path:
            return

        path = Path(file_path)
        suffix = path.suffix.lower()

        try:
            if suffix == ".csv":
                self._save_results_csv(path)
            elif suffix == ".json":
                self._save_results_json(path)
            else:
                write_text_file(path, self._results_text())

            messagebox.showinfo("Save Successful", f"Results saved to {path}")
        except Exception as exc:
            messagebox.showerror("Save Failed", f"Failed to save results: {exc}")

    def _save_results_csv(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            metadata = dict(timestamp=self.scan_timestamp, outcome=self.scan_outcome, **self.last_config)
            writer = csv.DictWriter(handle, fieldnames=["address", "status", "response_time_ms", "details", *metadata])
            writer.writeheader()
            for row in self.scan_results or [{}]:
                details = row.get("details", "")
                if not isinstance(details, str):
                    details = json.dumps(details, ensure_ascii=False)
                writer.writerow({**row, "details": details, **metadata})

    def _save_results_json(self, path: Path) -> None:
        payload = {
            "timestamp": self.scan_timestamp,
            "outcome": self.scan_outcome,
            "config": self.last_config,
            "summary": self.last_summary,
            "results": self.scan_results,
            "log": self.scan_lines,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
