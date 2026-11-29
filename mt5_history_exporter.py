import calendar
import csv
import os
import queue
import re
import subprocess
import sys
import threading
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

BG = "#0b1020"
PANEL = "#121a2b"
INNER = "#182338"
FG = "#e8eef8"
MUTED = "#9aa9c0"
ACCENT = "#68a7ff"
BORDER = "#26344d"

TFS = {
    "M1": "TIMEFRAME_M1", "M2": "TIMEFRAME_M2", "M3": "TIMEFRAME_M3",
    "M4": "TIMEFRAME_M4", "M5": "TIMEFRAME_M5", "M6": "TIMEFRAME_M6",
    "M10": "TIMEFRAME_M10", "M12": "TIMEFRAME_M12", "M15": "TIMEFRAME_M15",
    "M20": "TIMEFRAME_M20", "M30": "TIMEFRAME_M30", "H1": "TIMEFRAME_H1",
    "H2": "TIMEFRAME_H2", "H3": "TIMEFRAME_H3", "H4": "TIMEFRAME_H4",
    "H6": "TIMEFRAME_H6", "H8": "TIMEFRAME_H8", "H12": "TIMEFRAME_H12",
    "D1": "TIMEFRAME_D1", "W1": "TIMEFRAME_W1", "MN1": "TIMEFRAME_MN1",
}

MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
WEEKDAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class ExportCancelled(Exception):
    """Raised when the user requests a safe cancellation between MT5 requests."""


class CalendarPopup:
    """A lightweight date picker built with Tkinter; no extra package needed."""

    def __init__(self, app, variable, anchor=None):
        self.app = app
        self.variable = variable
        self.anchor = anchor
        try:
            initial = app.parse_date(variable.get())
        except ValueError:
            initial = datetime.now(timezone.utc).date()
        self.year = initial.year
        self.month = initial.month

        self.window = tk.Toplevel(app.r)
        self.window.title("Select date")
        self.window.configure(bg=PANEL)
        self.window.resizable(False, False)
        self.window.transient(app.r)
        self.window.bind("<Escape>", lambda _event: self.window.destroy())
        self.window.bind("<Destroy>", self._on_destroy, add="+")

        outer = ttk.Frame(self.window, style="Card.TFrame", padding=14)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer, style="Card.TFrame")
        header.pack(fill="x", pady=(0, 8))
        ttk.Button(header, text="‹", width=3, style="Secondary.TButton",
                   command=self.previous_month).pack(side="left")
        self.month_label = ttk.Label(header, text="", style="CardTitle.TLabel", anchor="center")
        self.month_label.pack(side="left", fill="x", expand=True, padx=10)
        ttk.Button(header, text="›", width=3, style="Secondary.TButton",
                   command=self.next_month).pack(side="right")

        self.days_frame = ttk.Frame(outer, style="Card.TFrame")
        self.days_frame.pack()
        for col, weekday in enumerate(WEEKDAYS_EN):
            ttk.Label(
                self.days_frame, text=weekday, style="Muted.TLabel", anchor="center", width=4
            ).grid(row=0, column=col, padx=1, pady=(0, 4))

        ttk.Label(outer, text="Select a day", style="Muted.TLabel").pack(anchor="w", pady=(8, 0))
        self.render_days()
        self.window.update_idletasks()
        self.position_window()
        try:
            self.window.grab_set()
            self.window.focus_set()
        except tk.TclError:
            pass

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self.window:
            return
        if getattr(self.app, "calendar_popup", None) is self:
            self.app.calendar_popup = None

    def position_window(self):
        """Keep the date picker on-screen, including when the app is near an edge."""
        try:
            self.window.update_idletasks()
            width = self.window.winfo_reqwidth()
            height = self.window.winfo_reqheight()
            if self.anchor is not None and self.anchor.winfo_exists():
                x = self.anchor.winfo_rootx()
                y = self.anchor.winfo_rooty() + self.anchor.winfo_height()
            else:
                x = self.app.r.winfo_rootx() + max(0, (self.app.r.winfo_width() - width) // 2)
                y = self.app.r.winfo_rooty() + max(0, (self.app.r.winfo_height() - height) // 2)
            vx = self.app.r.winfo_vrootx()
            vy = self.app.r.winfo_vrooty()
            vw = max(1, self.app.r.winfo_vrootwidth())
            vh = max(1, self.app.r.winfo_vrootheight())
            x = max(vx, min(x, vx + vw - width))
            if y + height > vy + vh:
                anchor_y = self.anchor.winfo_rooty() if self.anchor is not None else y
                y = anchor_y - height
            y = max(vy, min(y, vy + vh - height))
            self.window.geometry(f"+{x}+{y}")
        except tk.TclError:
            # Geometry positioning is best-effort; the picker remains usable.
            return

    def previous_month(self):
        if self.month == 1:
            self.month, self.year = 12, self.year - 1
        else:
            self.month -= 1
        self.render_days()

    def next_month(self):
        if self.month == 12:
            self.month, self.year = 1, self.year + 1
        else:
            self.month += 1
        self.render_days()

    def render_days(self):
        self.month_label.configure(text=f"{MONTHS_EN[self.month - 1]} {self.year}")
        for child in self.days_frame.winfo_children():
            if int(child.grid_info().get("row", 0)) > 0:
                child.destroy()
        today = datetime.now(timezone.utc).date()
        selected = None
        try:
            selected = self.app.parse_date(self.variable.get())
        except ValueError:
            pass
        weeks = calendar.Calendar(firstweekday=calendar.MONDAY).monthdayscalendar(self.year, self.month)
        for row_idx, week in enumerate(weeks, start=1):
            for col_idx, day_num in enumerate(week):
                if not day_num:
                    ttk.Label(self.days_frame, text="", width=4).grid(
                        row=row_idx, column=col_idx, padx=1, pady=1
                    )
                    continue
                this_date = date(self.year, self.month, day_num)
                style = "SelectedCalendar.TButton" if this_date == selected else "Calendar.TButton"
                btn = ttk.Button(
                    self.days_frame,
                    text=str(day_num),
                    width=3,
                    style=style,
                    command=lambda d=this_date: self.choose(d),
                )
                if this_date > today:
                    btn.state(["disabled"])
                btn.grid(row=row_idx, column=col_idx, padx=1, pady=1, sticky="nsew")

    def choose(self, value):
        self.variable.set(value.strftime("%d.%m.%Y"))
        self.window.destroy()


class App:
    def __init__(self, root):
        self.r = root
        self.r.title("MT5 History Exporter")
        # Start within the available desktop rather than forcing the window
        # under the taskbar on smaller laptops or remote-desktop sessions.
        screen_w = max(800, self.r.winfo_screenwidth())
        screen_h = max(600, self.r.winfo_screenheight())
        initial_w = min(960, screen_w - 48)
        initial_h = min(760, screen_h - 90)
        initial_x = max(0, (screen_w - initial_w) // 2)
        initial_y = max(0, (screen_h - initial_h) // 2)
        self.r.geometry(f"{initial_w}x{initial_h}+{initial_x}+{initial_y}")
        self.r.minsize(min(800, initial_w), min(540, initial_h))
        self.r.configure(bg=BG)
        self.q = queue.Queue()
        self.busy = False
        self.refresh_in_progress = False
        self.cancel_event = threading.Event()
        self.export_state_lock = threading.Lock()
        self.export_committed = False
        self.close_after_export = False
        self.calendar_popup = None
        # MetaTrader5 keeps a process-wide terminal connection. Serialise all
        # API operations so a refresh cannot shut down a connection during export.
        self.mt5_lock = threading.Lock()
        self.syms = []
        self.date_entries = {}
        self._symbol_committed = False
        self.symbol = tk.StringVar()
        self._symbol_last_value = self.symbol.get()
        self.start = tk.StringVar(value="01.01.2020")
        self.end = tk.StringVar(value=datetime.now(timezone.utc).date().strftime("%d.%m.%Y"))
        self.kind = tk.StringVar(value="OHLC")
        self.tf = tk.StringVar(value="M1")
        self.name = tk.StringVar()
        self.folder = tk.StringVar(value=str(Path.home() / "MT5_History"))
        self.pct = tk.DoubleVar(value=0)
        self._log_max_lines = 500
        self.export_controls = []
        self.style()
        self.ui()
        # Trace the variable itself instead of relying only on KeyRelease.
        # This also catches paste, cut, select-all/delete, and other edits.
        self._symbol_last_value = self.symbol.get()
        self._symbol_trace_id = self.symbol.trace_add("write", self.on_symbol_value_changed)
        self.r.protocol("WM_DELETE_WINDOW", self.on_close)
        self.r.bind("<Configure>", self.on_root_configure, add="+")
        self.r.after(100, self.poll)
        self.refresh()

    def style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, font=("Segoe UI", 10))
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG)
        s.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        s.configure("Hero.TLabel", background=BG, foreground=FG, font=("Segoe UI Semibold", 23))
        s.configure("CardTitle.TLabel", background=PANEL, foreground=FG, font=("Segoe UI Semibold", 11))
        s.configure("TEntry", fieldbackground=INNER, foreground=FG, insertcolor=FG,
                    bordercolor=BORDER, padding=8)
        s.configure("TCombobox", fieldbackground=INNER, background=INNER, foreground=FG,
                    arrowcolor=FG, bordercolor=BORDER, padding=8)
        s.map("TCombobox", fieldbackground=[("readonly", INNER)], foreground=[("readonly", FG)])
        s.configure("TButton", background=ACCENT, foreground="#07111f",
                    borderwidth=0, padding=(12, 8), font=("Segoe UI Semibold", 10))
        s.map("TButton", background=[("active", "#8abaff"), ("disabled", "#42516a")])
        s.configure("Secondary.TButton", background=INNER, foreground=FG,
                    padding=(12, 8), borderwidth=0)
        s.map("Secondary.TButton", background=[("active", "#263650")])
        s.configure("Horizontal.TProgressbar", troughcolor=INNER, background=ACCENT)
        s.configure("Calendar.TButton", background=INNER, foreground=FG, padding=(3, 5))
        s.configure("SelectedCalendar.TButton", background=ACCENT, foreground="#07111f", padding=(3, 5))
        s.configure("TCheckbutton", background=PANEL, foreground=FG)
        s.configure("TScrollbar", background=INNER, troughcolor=PANEL, bordercolor=PANEL,
                    arrowcolor=FG)

    def ui(self):
        outer = ttk.Frame(self.r, padding=18)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        self.content = ttk.Frame(canvas)
        self.content.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=self.content, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(canvas_window, width=e.width))
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        hero = ttk.Frame(self.content)
        hero.pack(fill="x", pady=(0, 14))
        ttk.Label(hero, text="MT5 HISTORY EXPORTER", style="Hero.TLabel").pack(anchor="w")
        ttk.Label(hero, text="Export historical market data directly from your MetaTrader 5 terminal",
                  foreground=MUTED).pack(anchor="w", pady=(4, 0))

        card = ttk.Frame(self.content, style="Card.TFrame", padding=16)
        card.pack(fill="x", pady=(0, 12))
        ttk.Label(card, text="1. MARKET & DATE RANGE", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 12))

        symbol_row = ttk.Frame(card, style="Card.TFrame")
        symbol_row.pack(fill="x", pady=(0, 10))
        ttk.Label(symbol_row, text="Symbol", style="Muted.TLabel").pack(anchor="w")
        self.symbol_box = ttk.Combobox(symbol_row, textvariable=self.symbol)
        self.symbol_box.pack(fill="x", pady=(4, 0))
        self.symbol_box.bind("<KeyRelease>", self.on_symbol_key)
        self.symbol_box.bind("<<ComboboxSelected>>", self.on_symbol_selected)
        self.symbol_box.bind("<FocusOut>", self.on_symbol_focus_out)

        dates = ttk.Frame(card, style="Card.TFrame")
        dates.pack(fill="x", pady=(0, 10))
        for label, key, variable in (("Start date (UTC)", "start", self.start), ("End date (UTC)", "end", self.end)):
            group = ttk.Frame(dates, style="Card.TFrame")
            group.pack(side="left", fill="x", expand=True, padx=(0, 10))
            ttk.Label(group, text=label, style="Muted.TLabel").pack(anchor="w")
            row = ttk.Frame(group, style="Card.TFrame")
            row.pack(fill="x", pady=(4, 0))
            entry = ttk.Entry(row, textvariable=variable)
            entry.pack(side="left", fill="x", expand=True)
            btn = ttk.Button(row, text="▦", width=3, style="Secondary.TButton",
                             command=lambda v=variable, a=entry: self.open_calendar(v, a))
            btn.pack(side="left", padx=(6, 0))
            self.date_entries[key] = entry

        options = ttk.Frame(card, style="Card.TFrame")
        options.pack(fill="x", pady=(0, 10))
        kind_group = ttk.Frame(options, style="Card.TFrame")
        kind_group.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ttk.Label(kind_group, text="Data type", style="Muted.TLabel").pack(anchor="w")
        kind_box = ttk.Combobox(kind_group, textvariable=self.kind,
                                values=("OHLC", "Open price", "Close price", "Tick data"), state="readonly")
        kind_box.pack(fill="x", pady=(4, 0))
        kind_box.bind("<<ComboboxSelected>>", self.on_kind_changed)
        tf_group = ttk.Frame(options, style="Card.TFrame")
        tf_group.pack(side="left", fill="x", expand=True)
        ttk.Label(tf_group, text="Timeframe (bars only)", style="Muted.TLabel").pack(anchor="w")
        tf_box = ttk.Combobox(tf_group, textvariable=self.tf, values=tuple(TFS), state="readonly")
        tf_box.pack(fill="x", pady=(4, 0))

        output = ttk.Frame(self.content, style="Card.TFrame", padding=16)
        output.pack(fill="x", pady=(0, 12))
        ttk.Label(output, text="2. OUTPUT", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 12))
        ttk.Label(output, text="Output folder", style="Muted.TLabel").pack(anchor="w")
        folder_row = ttk.Frame(output, style="Card.TFrame")
        folder_row.pack(fill="x", pady=(4, 10))
        ttk.Entry(folder_row, textvariable=self.folder).pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text="Browse…", style="Secondary.TButton",
                   command=self.browse_folder).pack(side="left", padx=(8, 0))
        ttk.Label(output, text="Custom CSV filename (optional)", style="Muted.TLabel").pack(anchor="w")
        ttk.Entry(output, textvariable=self.name).pack(fill="x", pady=(4, 0))

        actions = ttk.Frame(self.content)
        actions.pack(fill="x", pady=(0, 12))
        self.export_button = ttk.Button(actions, text="Export data", command=self.start_export)
        self.export_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="Cancel export", style="Secondary.TButton",
                                        command=self.cancel_export, state="disabled")
        self.cancel_button.pack(side="left", padx=(8, 0))
        self.refresh_button = ttk.Button(actions, text="Refresh symbols", style="Secondary.TButton",
                                         command=self.refresh)
        self.refresh_button.pack(side="right")

        status = ttk.Frame(self.content, style="Card.TFrame", padding=16)
        status.pack(fill="x")
        ttk.Label(status, text="3. EXPORT STATUS", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 10))
        self.status_label = ttk.Label(status, text="Connecting to MetaTrader 5…", style="Muted.TLabel")
        self.status_label.pack(anchor="w", fill="x")
        self.progress = ttk.Progressbar(status, maximum=100, variable=self.pct)
        self.progress.pack(fill="x", pady=(10, 6))
        self.progress_detail = ttk.Label(status, text="", style="Muted.TLabel")
        self.progress_detail.pack(anchor="w", fill="x")
        self.log_text = tk.Text(status, height=8, bg=INNER, fg=FG, insertbackground=FG,
                                relief="flat", wrap="word", padx=10, pady=8, state="disabled")
        self.log_text.pack(fill="x", pady=(12, 0))
        self.export_controls.extend((self.symbol_box, self.date_entries["start"], self.date_entries["end"],
                                     kind_box, tf_box))

    def on_root_configure(self, event):
        if event.widget is self.r and self.calendar_popup is not None:
            self.calendar_popup.position_window()

    def open_calendar(self, variable, anchor):
        if self.calendar_popup is not None:
            try:
                self.calendar_popup.window.destroy()
            except tk.TclError:
                pass
        self.calendar_popup = CalendarPopup(self, variable, anchor)

    def parse_date(self, value):
        value = value.strip()
        for fmt in ("%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
        raise ValueError("Enter a valid date (DD.MM.YYYY).")

    def log(self, message):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > self._log_max_lines:
            self.log_text.delete("1.0", f"{lines - self._log_max_lines}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self.log(item[1])
                elif kind == "status":
                    self.status_label.configure(text=item[1])
                elif kind == "progress":
                    self.pct.set(item[1])
                elif kind == "progress_detail":
                    self.progress_detail.configure(text=item[1])
                elif kind == "symbols":
                    self.syms = item[1]
                    self.update_symbol_suggestions()
                    self.status_label.configure(text=f"Connected · {len(self.syms):,} symbols available")
                    self.log("MetaTrader 5 connection ready.")
                elif kind == "done":
                    self.busy = False
                    self.set_export_controls(True)
                    self.cancel_button.configure(state="disabled")
                    self.export_button.configure(state="normal")
                    self.progress_detail.configure(text="Export complete")
                    self.log(item[1].replace("\n", " · "))
                    messagebox.showinfo("Export complete", item[1])
                elif kind == "error":
                    self.busy = False
                    self.set_export_controls(True)
                    self.cancel_button.configure(state="disabled")
                    self.export_button.configure(state="normal")
                    self.status_label.configure(text="Export failed")
                    self.log(item[1])
                    messagebox.showerror("Export failed", item[1])
                elif kind == "cancelled":
                    self.busy = False
                    self.set_export_controls(True)
                    self.cancel_button.configure(state="disabled")
                    self.export_button.configure(state="normal")
                    self.status_label.configure(text="Export cancelled")
                    self.log("Export cancelled safely. Existing output file was kept unchanged.")
                elif kind == "refresh_done":
                    self.refresh_in_progress = False
                    if not self.busy:
                        self.refresh_button.configure(state="normal")
        except queue.Empty:
            pass
        if self.r.winfo_exists():
            self.r.after(100, self.poll)

    def set_export_controls(self, enabled):
        state = "normal" if enabled else "disabled"
        for control in self.export_controls:
            control.configure(state=state)
        self.refresh_button.configure(state="normal" if enabled else "disabled")
        self.cancel_button.configure(state="disabled" if enabled else "normal")

    def on_symbol_value_changed(self, *_args):
        current = self.symbol.get()
        if current != self._symbol_last_value:
            self._symbol_last_value = current
            self._symbol_committed = False
            if self.syms:
                self.update_symbol_suggestions()

    def on_symbol_key(self, event):
        if event.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape", "Tab"):
            return
        self.update_symbol_suggestions()

    def update_symbol_suggestions(self):
        text = self.symbol.get().strip().casefold()
        if not text:
            values = self.syms[:200]
        else:
            values = [s for s in self.syms if text in s.casefold()][:200]
        self.symbol_box.configure(values=values)
        if values and self.symbol_box.focus_get() == self.symbol_box:
            try:
                self.symbol_box.event_generate("<Down>")
            except tk.TclError:
                pass

    def on_symbol_selected(self, _event=None):
        self._symbol_committed = True
        self.symbol_box.selection_clear()
        self.symbol_box.icursor("end")

    def on_symbol_focus_out(self, _event=None):
        self.r.after(150, self.close_symbol_suggestions)

    def close_symbol_suggestions(self):
        try:
            self.symbol_box.event_generate("<Escape>")
        except tk.TclError:
            pass

    def on_kind_changed(self, _event=None):
        self.tf_box_state()

    def tf_box_state(self):
        for control in self.export_controls:
            if isinstance(control, ttk.Combobox) and control.cget("textvariable") == str(self.tf):
                control.configure(state="disabled" if self.kind.get() == "Tick data" else "readonly")
                break

    def browse_folder(self):
        folder = filedialog.askdirectory(initialdir=self.folder.get() or str(Path.home()))
        if folder:
            self.folder.set(folder)

    def open_folder(self, folder_text):
        try:
            path = Path(folder_text).expanduser()
            if not path.exists():
                return
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            self.log(f"Could not open output folder: {exc}")

    def validate_config(self):
        symbol = self.symbol.get().strip()
        if not symbol:
            raise ValueError("Enter a symbol, for example EURUSD.")
        if not re.fullmatch(r"[A-Za-z0-9._#@!$%^&()+={}\[\]-]+", symbol):
            raise ValueError("The symbol contains unsupported characters.")
        start = self.parse_date(self.start.get())
        end = self.parse_date(self.end.get())
        if end < start:
            raise ValueError("End date must not be earlier than start date.")
        if end > datetime.now(timezone.utc).date():
            raise ValueError("End date cannot be in the future (UTC).")
        kind = self.kind.get()
        if kind not in ("OHLC", "Open price", "Close price", "Tick data"):
            raise ValueError("Choose a valid data type.")
        timeframe = self.tf.get()
        if kind != "Tick data" and timeframe not in TFS:
            raise ValueError("Choose a valid timeframe.")
        folder_text = self.folder.get().strip()
        if not folder_text:
            raise ValueError("Choose an output folder.")
        folder = Path(folder_text).expanduser()
        if not folder.exists() or not folder.is_dir():
            raise ValueError("The output folder does not exist.")
        filename = self.name.get().strip()
        if filename:
            filename = filename if filename.lower().endswith(".csv") else filename + ".csv"
            if Path(filename).name != filename or filename in (".", ".."):
                raise ValueError("Enter a filename only, not a path.")
            if any(ch in filename for ch in '<>:"/\\|?*'):
                raise ValueError("The filename contains unsupported characters.")
        return {
            "symbol": symbol, "a": start, "b": end, "kind": kind,
            "tf": timeframe, "folder": folder, "filename": filename,
        }

    def start_export(self):
        if self.busy or self.refresh_in_progress:
            return
        try:
            config = self.validate_config()
        except (ValueError, OSError) as exc:
            messagebox.showwarning("Check export settings", str(exc))
            return
        self.busy = True
        self.cancel_event.clear()
        self.export_committed = False
        self.set_export_controls(False)
        self.export_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.pct.set(0)
        self.progress_detail.configure(text="Preparing export…")
        self.status_label.configure(text="Export in progress…")
        threading.Thread(target=self.export_worker, args=(config,), daemon=True).start()

    def cancel_export(self):
        with self.export_state_lock:
            if self.busy and not self.export_committed:
                self.cancel_event.set()
                self.cancel_button.configure(state="disabled")
                self.log("Cancellation requested; waiting for the current MetaTrader 5 request…")

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise ExportCancelled("Export cancelled by user.")

    def on_close(self):
        if self.busy:
            if messagebox.askyesno("Export in progress", "Cancel the export and close the application after the current MT5 request finishes?"):
                self.close_after_export = True
                self.cancel_export()
            return
        self.r.destroy()

    def refresh(self):
        if self.refresh_in_progress or self.busy:
            return
        self.refresh_in_progress = True
        self.refresh_button.configure(state="disabled")
        self.status_label.configure(text="Connecting to MetaTrader 5…")
        threading.Thread(target=self.refresh_worker, daemon=True).start()

    def refresh_worker(self):
        try:
            with self.mt5_lock:
                import MetaTrader5 as mt5
                if not mt5.initialize():
                    raise RuntimeError(f"MetaTrader 5 initialization failed: {mt5.last_error()}")
                symbols = mt5.symbols_get()
                if symbols is None:
                    raise RuntimeError(f"Could not load symbols: {mt5.last_error()}")
                names = sorted({symbol.name for symbol in symbols})
                self.q.put(("symbols", names))
                mt5.shutdown()
        except Exception as exc:
            self.q.put(("status", "MetaTrader 5 is not connected"))
            self.q.put(("log", f"Connection failed: {exc}"))
            self.q.put(("error", f"Could not connect to MetaTrader 5.\n\n{exc}\n\nMake sure the terminal is installed, running and logged in, then click Refresh symbols."))
        finally:
            self.q.put(("refresh_done",))

    def mt5_module(self):
        try:
            import MetaTrader5 as mt5
            return mt5
        except ImportError as exc:
            raise RuntimeError("The MetaTrader5 Python package is missing from this build. Reinstall the application.") from exc

    def mt5_connection(self):
        mt5 = self.mt5_module()
        if not mt5.initialize():
            raise RuntimeError(f"MetaTrader 5 initialization failed: {mt5.last_error()}")
        return mt5

    def utc_timestamp(self, value):
        return int(datetime.combine(value, time.min, tzinfo=timezone.utc).timestamp())

    def csv_value(self, column, item):
        value = getattr(item, column)
        if column == "time":
            return datetime.fromtimestamp(int(value), timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if column == "time_msc":
            return datetime.fromtimestamp(int(value) / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        if isinstance(value, float):
            return format(value, ".15g")
        return value

    def commit_export_file(self, temp_path, output_path, overwrite):
        if overwrite:
            os.replace(temp_path, output_path)
        else:
            # Hard-link creation is atomic and fails if another process already created the target.
            os.link(temp_path, output_path)
            temp_path.unlink()

    def build_output_path(self, config):
        folder = config["folder"]
        filename = config["filename"] or f"{config['symbol']}_{config['kind'].replace(' ', '_')}_{config['a']}_{config['b']}.csv"
        return folder / filename

    def start_output_file(self, output_path):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = output_path.with_name(f".{output_path.name}.{uuid.uuid4().hex}.tmp")
        return temp_path

    def prepare_export(self, config):
        output_path = self.build_output_path(config)
        overwrite = output_path.exists()
        if overwrite and not messagebox.askyesno("Overwrite file?", f"{output_path}\n\nThis file already exists. Replace it after a successful export?"):
            raise ExportCancelled("Export cancelled; existing file was not changed.")
        config["overwrite_confirmed"] = overwrite
        return output_path

    def export_worker(self, config):
        try:
            with self.mt5_lock:
                mt = self.mt5_connection()
                try:
                    if not mt.symbol_select(config["symbol"], True):
                        raise RuntimeError(f"Could not select {config['symbol']}: {mt.last_error()}")
                    output_path = self.prepare_export(config)
                    temp_path = self.start_output_file(output_path)
                    record_count = 0
                    first_timestamp = None
                    last_timestamp = None
                    last_bar_timestamp = None
                    empty_bar_chunks = []
                    empty_tick_chunks = []
                    total_seconds = max(1, (config["b"] - config["a"]).days + 1) * 86400
                    start = datetime.combine(config["a"], time.min, tzinfo=timezone.utc)
                    end = datetime.combine(config["b"] + timedelta(days=1), time.min, tzinfo=timezone.utc)
                    with temp_path.open("w", newline="", encoding="utf-8-sig") as handle:
                        writer = csv.writer(handle)
                        if config["kind"] == "Tick data":
                            columns = ("time_msc", "bid", "ask", "last", "volume", "flags", "volume_real")
                            writer.writerow(columns)
                            current = start
                            while current < end:
                                self.check_cancelled()
                                next_time = min(current + timedelta(days=1), end)
                                ticks = mt.copy_ticks_range(config["symbol"], current, next_time - timedelta(milliseconds=1), mt.COPY_TICKS_ALL)
                                if ticks is None:
                                    raise RuntimeError(f"MT5 tick request failed: {mt.last_error()}")
                                chunk_count = 0
                                for tick in ticks:
                                    stamp_ms = int(tick.time_msc)
                                    stamp_s = stamp_ms // 1000
                                    if last_timestamp is not None and stamp_ms < last_timestamp * 1000:
                                        raise RuntimeError("MetaTrader 5 returned out-of-order tick data. Export stopped to avoid a misleading CSV.")
                                    if first_timestamp is None:
                                        first_timestamp = stamp_s
                                    last_timestamp = stamp_s
                                    writer.writerow([self.csv_value(column, tick) for column in columns])
                                    record_count += 1
                                    chunk_count += 1
                                    if record_count % 10000 == 0:
                                        self.check_cancelled()
                                if chunk_count == 0:
                                    empty_tick_chunks.append(current.date())
                                current = next_time
                                self.q.put(("progress", min(90, (current - start).total_seconds() / total_seconds * 90)))
                                self.q.put(("progress_detail", f"Tick data · through {(current - timedelta(milliseconds=1)).date()} · {record_count:,} records"))
                        else:
                            timeframe = getattr(mt, TFS[config["tf"]])
                            if config["kind"] == "OHLC":
                                columns = ("time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume")
                            elif config["kind"] == "Open price":
                                columns = ("time", "open")
                            else:
                                columns = ("time", "close")
                            writer.writerow(columns)
                            current = start
                            while current < end:
                                self.check_cancelled()
                                next_time = min(current + timedelta(days=31), end)
                                rates = mt.copy_rates_range(config["symbol"], timeframe, current, next_time - timedelta(seconds=1))
                                if rates is None:
                                    raise RuntimeError(f"MT5 bar request failed: {mt.last_error()}")
                                chunk_count = 0
                                for rate in rates:
                                    stamp_s = int(rate.time)
                                    if last_bar_timestamp is not None and stamp_s < last_bar_timestamp:
                                        raise RuntimeError("MetaTrader 5 returned out-of-order bar data. Export stopped to avoid a misleading CSV.")
                                    if first_timestamp is None:
                                        first_timestamp = stamp_s
                                    last_timestamp = stamp_s
                                    last_bar_timestamp = stamp_s
                                    writer.writerow([self.csv_value(column, rate) for column in columns])
                                    record_count += 1
                                    chunk_count += 1
                                    if record_count % 10000 == 0:
                                        self.check_cancelled()
                                if chunk_count == 0:
                                    empty_bar_chunks.append((current.date(), (next_time - timedelta(seconds=1)).date()))
                                current = next_time
                                self.q.put(("progress", min(90, (current - start).total_seconds() / total_seconds * 90)))
                                self.q.put(("progress_detail", f"Bar data · through {(current - timedelta(seconds=1)).date()} · {record_count:,} records"))

                        if record_count == 0:
                            if config["kind"] == "Tick data":
                                raise RuntimeError(f"No tick records were returned for the selected range. Check the symbol, broker history, and MT5 connection. MT5: {mt.last_error()}")
                            raise RuntimeError(f"No bars were returned for the selected range. Check your broker history and Tools > Options > Charts > Max. bars in chart. MT5: {mt.last_error()}")

                    with self.export_state_lock:
                        self.check_cancelled()
                        if output_path.exists() and not config.get("overwrite_confirmed", False):
                            raise FileExistsError(f"The destination file appeared during this export and was not overwritten:\n{output_path}\nChoose a different file name or confirm overwrite in a new export.")
                        self.commit_export_file(temp_path, output_path, config.get("overwrite_confirmed", False))
                        self.export_committed = True
                except Exception:
                    try:
                        temp_path.unlink(missing_ok=True)
                    except (OSError, UnboundLocalError):
                        pass
                    raise
                finally:
                    mt.shutdown()

            first = datetime.fromtimestamp(first_timestamp, timezone.utc)
            last = datetime.fromtimestamp(last_timestamp, timezone.utc)
            warnings = []
            if first.date() > config["a"]:
                warnings.append(f"first returned record is {first.date()}, later than requested start; the market may have been closed or earlier history may be unavailable")
            if last.date() < config["b"]:
                warnings.append(f"last returned record is {last.date()}, earlier than requested end; the market may have been closed or later history may be unavailable")
            if empty_bar_chunks:
                preview = ", ".join(f"{a}–{b}" if a != b else str(a) for a, b in empty_bar_chunks[:3])
                suffix = "…" if len(empty_bar_chunks) > 3 else ""
                warnings.append(f"no bars were returned in {len(empty_bar_chunks)} bar-download chunk(s) (up to 31 days) ({preview}{suffix}); check for missing broker history")
            if empty_tick_chunks:
                preview = ", ".join(str(day) for day in empty_tick_chunks[:5])
                suffix = "…" if len(empty_tick_chunks) > 5 else ""
                warnings.append(f"no ticks were returned on {len(empty_tick_chunks)} requested day(s) ({preview}{suffix}); weekends, market closures, and missing history can all cause this")
            report = (
                f"File: {output_path}\nRecords: {record_count:,}\n"
                f"Requested: {config['a']} to {config['b']} UTC\n"
                f"Data returned: {first:%Y-%m-%d %H:%M:%S} to {last:%Y-%m-%d %H:%M:%S} UTC"
            )
            if warnings:
                report += "\nWARNING: " + "; ".join(warnings) + "."
            self.q.put(("progress", 100))
            self.q.put(("done", report))
        except ExportCancelled as exc:
            self.q.put(("cancelled", str(exc)))
        except Exception as exc:
            self.q.put(("error", str(exc)))
        finally:
            self.q.put(("refresh_done",))
            if self.close_after_export:
                self.q.put(("close",))


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()
