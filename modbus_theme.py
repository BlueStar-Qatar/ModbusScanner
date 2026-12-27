"""Palette and widget styling for the application window."""
from tkinter import ttk


class ThemeMixin:
    def apply_theme(self, mode: str) -> None:
        mode = "dark" if mode == "dark" else "light"
        self.theme_mode = mode

        if mode == "dark":
            header_bg = "#0b2c6b"
            header_text = "#e2e8f0"
            header_title = "#f8fafc"
            header_muted = "#cbd5e1"
            header_divider = "#1e3a8a"
        else:
            header_bg = "#eaf2ff"
            header_text = "#0f172a"
            header_title = "#0b2c6b"
            header_muted = "#334155"
            header_divider = "#c7d2fe"

        header_title_font = ("Segoe UI", 22, "bold")
        header_subtitle_font = ("Segoe UI", 10)

        if mode == "dark":
            app_bg = "#0b1220"
            surface = "#111827"
            text_color = "#e2e8f0"
            muted_text = "#94a3b8"
            accent = "#245fb8"
            accent_hover = "#3b82f6"
            border = "#334155"
            log_bg = "#0b1220"
            log_fg = "#e2e8f0"
        else:
            app_bg = "#f7f9fc"
            surface = "#ffffff"
            text_color = "#0f172a"
            muted_text = "#475569"
            accent = "#1d4ed8"
            accent_hover = "#1e40af"
            border = "#c7d2fe"
            log_bg = "#ffffff"
            log_fg = "#0f172a"

        self._theme_change_in_progress = True
        try:
            if self.dark_mode_var.get() != (mode == "dark"):
                self.dark_mode_var.set(mode == "dark")
        finally:
            self._theme_change_in_progress = False

        # Update root/tk widgets that aren't style-driven
        try:
            self.root.configure(background=app_bg)
        except Exception:
            pass
        try:
            self.header_divider.configure(background=header_divider)
        except Exception:
            pass
        if hasattr(self, "result_text"):
            try:
                self.result_text.configure(background=log_bg, foreground=log_fg, insertbackground=log_fg)
            except Exception:
                pass

        def configure_controls():
            self.style = ttk.Style(self.root)
            self.style.theme_use("clam")
            self.style.configure(".", background=app_bg, foreground=text_color, bordercolor=border,
                                 lightcolor=app_bg, darkcolor=app_bg, troughcolor=border)

            self.style.configure("TFrame", background=app_bg)
            self.style.configure("TLabel", background=app_bg, foreground=text_color, font=("Segoe UI", 10))

            self.style.configure("Header.TFrame", background=header_bg)
            self.style.configure("Header.TLabel", background=header_bg, foreground=header_text)
            self.style.configure(
                "HeaderTitle.TLabel",
                background=header_bg,
                foreground=header_title,
                font=header_title_font,
            )
            self.style.configure(
                "HeaderSubtitle.TLabel",
                background=header_bg,
                foreground=header_muted,
                font=("Segoe UI", 10),
            )

            self.style.configure("TNotebook", background=app_bg, borderwidth=0)
            tab_bg = "#1e293b" if mode == "dark" else "#dde9ff"
            self.style.configure("TNotebook.Tab", background=tab_bg, foreground=text_color, padding=(14, 8))
            self.style.map("TNotebook.Tab", background=[("selected", accent)], foreground=[("selected", "#ffffff")],
                           padding=[("selected", (14, 8))])

            self.style.configure("TLabelframe", background=app_bg, bordercolor=border, relief="solid", borderwidth=1)
            self.style.configure("TLabelframe.Label", background=app_bg, foreground=text_color, font=("Segoe UI", 10, "bold"))
            self.style.configure("Hint.TLabel", background=app_bg, foreground=muted_text)
            self.style.configure("TPanedwindow", background=app_bg)

            for name in ("TEntry", "TCombobox"):
                self.style.configure(name, fieldbackground=surface, foreground=text_color, font=("Segoe UI", 10),
                                     padding=(5, 4), insertcolor=text_color, arrowcolor=text_color)
                self.style.map(name, fieldbackground=[("disabled", tab_bg), ("readonly", surface)],
                               foreground=[("disabled", muted_text), ("readonly", text_color)])
            self.root.option_add("*TCombobox*Listbox.background", surface)
            self.root.option_add("*TCombobox*Listbox.foreground", text_color)

            button_bg = "#334155" if mode == "dark" else "#e2e8f0"
            button_active = "#475569" if mode == "dark" else "#cbd5e1"
            self.style.configure(
                "TButton", background=button_bg, foreground=text_color, relief="flat", padding=(12, 6), font=("Segoe UI", 10)
            )
            self.style.map(
                "TButton",
                background=[("active", button_active), ("disabled", button_bg)],
                foreground=[("disabled", muted_text)],
            )
            self.style.configure("Primary.TButton", background=accent, foreground="#ffffff")
            self.style.map(
                "Primary.TButton",
                background=[("active", accent_hover), ("disabled", "#93c5fd")],
                foreground=[("disabled", "#f8fafc")],
            )
            self.style.configure("Danger.TButton", background="#ef4444" if mode == "dark" else "#d32f2f", foreground="#ffffff")
            self.style.map(
                "Danger.TButton",
                background=[("disabled", button_bg), ("active", "#dc2626" if mode == "dark" else "#b71c1c")],
                foreground=[("disabled", muted_text)],
            )

            self.style.configure("TCheckbutton", background=app_bg, foreground=text_color, font=("Segoe UI", 10))
            self.style.map("TCheckbutton", foreground=[("disabled", muted_text)])

            self.style.configure(
                "Treeview",
                background=surface,
                fieldbackground=surface,
                foreground=text_color,
                rowheight=round(28 * self.ui_scale),
                borderwidth=0,
                font=("Segoe UI", 10),
            )
            self.style.map("Treeview", background=[("selected", accent)], foreground=[("selected", "#ffffff")])
            self.style.configure("Treeview.Heading", background=tab_bg, foreground=text_color, relief="flat", font=("Segoe UI", 10, "bold"))
            self.style.map("Treeview.Heading", background=[("active", "#334155" if mode == "dark" else "#c7dbff")])

            self.style.configure("TProgressbar", troughcolor=tab_bg, background=accent)

        configure_controls()
        for widget, config in (
            (getattr(self, "header_frame", None), {"background": header_bg}),
            (getattr(self, "top_frame", None), {"background": header_bg}),
            (getattr(self, "logo_label", None), {"background": header_bg}),
            (
                getattr(self, "title_label", None),
                {
                    "background": header_bg,
                    "foreground": header_title,
                    "font": header_title_font,
                },
            ),
            (
                getattr(self, "description_label", None),
                {
                    "background": header_bg,
                    "foreground": header_muted,
                    "font": header_subtitle_font,
                },
            ),
        ):
            if widget is None:
                continue
            try:
                widget.configure(**config)
            except Exception:
                pass
        self._update_header_wraplength()

        if hasattr(self, "results_tree"):
            if mode == "dark":
                self.results_tree.tag_configure("responded", foreground="#86efac", background="#052e16")
                self.results_tree.tag_configure("exception", foreground="#fdba74", background="#451a03")
                self.results_tree.tag_configure("no_response", foreground="#e2e8f0", background="#0f172a")
                self.results_tree.tag_configure("error", foreground="#fca5a5", background="#450a0a")
            else:
                self.results_tree.tag_configure("responded", foreground="#166534", background="#dcfce7")
                self.results_tree.tag_configure("exception", foreground="#92400e", background="#fffbeb")
                self.results_tree.tag_configure("no_response", foreground="#475569", background="#f8fafc")
                self.results_tree.tag_configure("error", foreground="#991b1b", background="#fee2e2")
