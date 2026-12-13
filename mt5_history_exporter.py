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

def resource_path(relative_path):
    """Resolve assets from the source tree or a PyInstaller one-file bundle."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent
    return base_path / relative_path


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
        try:
            self.r.iconbitmap(str(resource_path("assets/mt5_history_exporter.ico")))
        except (OSError, tk.TclError):
            # The .ico is primarily a Windows asset; keep other Tk platforms usable.
            pass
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
                    arrowcolor=FG, padding=7)
        s.map("TCombobox", fieldbackground=[("readonly", INNER)], foreground=[("readonly", FG)])
        # Keep native ttk Combobox drop-downs consistent with the application's
        # dark palette instead of the default white Windows/Tk list and scrollbar.
        s.configure("ComboboxPopdownFrame", background=PANEL, bordercolor=BORDER,
                    borderwidth=1, relief="solid")
        s.configure("Vertical.TScrollbar", background=INNER, troughcolor=PANEL,
                    arrowcolor=MUTED, bordercolor=BORDER, lightcolor=INNER,
                    darkcolor=BORDER, relief="flat", arrowsize=12)
        s.map("Vertical.TScrollbar",
              background=[("pressed", ACCENT), ("active", "#263650")],
              arrowcolor=[("active", FG)])
        s.configure("Accent.TButton", background=ACCENT, foreground="#07101f",
                    font=("Segoe UI Semibold", 10), padding=(14, 10), borderwidth=0)
        s.map("Accent.TButton", background=[("active", "#8abaff"), ("disabled", "#42516a")])
        s.configure("Secondary.TButton", background=INNER, foreground=FG,
                    padding=(12, 8), borderwidth=0)
        s.map("Secondary.TButton", background=[("active", "#263650")])
        s.configure("Horizontal.TProgressbar", troughcolor=INNER, background=ACCENT)
        s.configure("Calendar.TButton", background=INNER, foreground=FG, padding=(3, 5))
        s.map("Calendar.TButton", background=[("active", "#263650")])
        s.configure("SelectedCalendar.TButton", background=ACCENT, foreground="#07101f", padding=(3, 5))
        s.map("SelectedCalendar.TButton", background=[("active", "#8abaff"), ("disabled", INNER)])

    def ui(self):
        # Put the existing layout in a vertically scrollable page. It remains
        # visually unchanged on large screens; the scrollbar appears only when
        # the window is too short to show all controls.
        self.page_host = ttk.Frame(self.r)
        self.page_host.pack(fill="both", expand=True)
        self.page_canvas = tk.Canvas(
            self.page_host, bg=BG, highlightthickness=0, borderwidth=0,
            yscrollincrement=20,
        )
        self.page_scrollbar = ttk.Scrollbar(
            self.page_host, orient="vertical", command=self.page_canvas.yview,
            style="Vertical.TScrollbar",
        )
        self.page_canvas.configure(yscrollcommand=self.page_scrollbar.set)
        self.page_canvas.pack(side="left", fill="both", expand=True)
        self.page_canvas.bind_all("<MouseWheel>", self.on_page_mousewheel, add="+")
        self.page_canvas.bind_all("<Button-4>", self.on_page_mousewheel_linux, add="+")
        self.page_canvas.bind_all("<Button-5>", self.on_page_mousewheel_linux, add="+")
        self._page_window = None
        outer = ttk.Frame(self.page_canvas, padding=25)
        self._page_window = self.page_canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", self.update_page_scrollregion, add="+")
        self.page_canvas.bind("<Configure>", self.resize_page_content, add="+")
        ttk.Label(outer, text="MT5 HISTORY EXPORTER", style="Hero.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="Export historical data from your connected MetaTrader 5 terminal to CSV",
            foreground=MUTED,
        ).pack(anchor="w", pady=(3, 17))

        card = ttk.Frame(outer, style="Card.TFrame", padding=18)
        card.pack(fill="x", pady=(0, 12))
        header = ttk.Frame(card, style="Card.TFrame")
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text="01  ·  Market & date range", style="CardTitle.TLabel").pack(side="left")
        self.refresh_btn = ttk.Button(header, text="↻ Refresh symbols", style="Secondary.TButton",
                                      command=self.refresh)
        self.refresh_btn.pack(side="right")

        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill="x")
        for i in range(4):
            grid.columnconfigure(i, weight=1)
        self.field(grid, "Symbol", self.symbol, 0, 0, key="symbol")
        self.field(grid, "Start date (UTC)", self.start, 0, 1, key="date_start")
        self.field(grid, "End date (UTC)", self.end, 0, 2, key="date_end")
        self.field(grid, "Data type", self.kind, 0, 3,
                   values=["Tick data", "OHLC", "Open prices", "Close prices"])
        self.field(grid, "Timeframe (not used for ticks)", self.tf, 1, 0, values=list(TFS))
        self.field(grid, "File name (optional)", self.name, 1, 1, span=3)

        storage = ttk.Frame(outer, style="Card.TFrame", padding=18)
        storage.pack(fill="x", pady=(0, 12))
        ttk.Label(storage, text="02  ·  Output location", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 10))
        row = ttk.Frame(storage, style="Card.TFrame")
        row.pack(fill="x")
        row.columnconfigure(0, weight=1)
        folder_entry = ttk.Entry(row, textvariable=self.folder)
        folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.export_controls.append((folder_entry, "normal"))
        folder_button = ttk.Button(row, text="Browse…", style="Secondary.TButton", command=self.pick)
        folder_button.grid(row=0, column=1)
        self.export_controls.append((folder_button, "normal"))
        ttk.Label(
            storage,
            text="Leave the file name blank to generate one from the symbol, date range, data type, and timeframe.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(9, 0))

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(2, 10))
        self.btn = ttk.Button(actions, text="Export data", style="Accent.TButton",
                              command=self.start_export)
        self.btn.pack(side="left")
        self.cancel_btn = ttk.Button(
            actions, text="Cancel export", style="Secondary.TButton",
            command=self.cancel_export, state="disabled",
        )
        self.cancel_btn.pack(side="left", padx=(10, 0))
        ttk.Button(actions, text="Open output folder", style="Secondary.TButton",
                   command=self.open_folder).pack(side="left", padx=10)
        self.progress_label = ttk.Label(outer, text="Ready.", foreground=MUTED, anchor="w")
        self.progress_label.pack(fill="x", pady=(3, 4))
        ttk.Progressbar(outer, variable=self.pct, maximum=100).pack(fill="x", pady=(0, 10))

        status_card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        status_card.pack(fill="both", expand=True)
        ttk.Label(status_card, text="03  ·  Status & data availability",
                  style="CardTitle.TLabel").pack(anchor="w")
        self.log = tk.Text(status_card, bg=INNER, fg=FG, insertbackground=FG,
                           relief="flat", wrap="word", font=("Consolas", 9),
                           padx=10, pady=8, height=5)
        self.log.pack(fill="both", expand=True, pady=(9, 0))
        self.log.configure(state="disabled")
        self.say("Ready. MetaTrader 5 must be running and logged in.")
        self.say("Choose dates using the calendar buttons or type them as DD.MM.YYYY (e.g. 01.01.2020).")
        self.say("Click the symbol field to see suggestions, then type to filter (e.g. EUR or W). You can also enter a symbol manually.")

    def resize_page_content(self, event=None):
        try:
            if self._page_window is not None:
                self.page_canvas.itemconfigure(self._page_window, width=max(1, self.page_canvas.winfo_width()))
            self.update_page_scrollregion()
        except tk.TclError:
            pass

    def on_page_mousewheel(self, event):
        """Scroll the page on wheel input without stealing native control behavior."""
        try:
            widget = self.r.winfo_containing(event.x_root, event.y_root)
            if widget is None or widget.winfo_toplevel() is not self.r:
                return None
            if widget.winfo_class() in {"TCombobox", "Listbox", "Text", "TEntry", "Entry", "Scrollbar"}:
                return None
            box = self.page_canvas.bbox("all")
            if not box or box[3] - box[1] <= self.page_canvas.winfo_height():
                return None
            units = max(1, abs(int(event.delta / 120)))
            self.page_canvas.yview_scroll(-units if event.delta > 0 else units, "units")
            self.hide_suggestions()
            return "break"
        except tk.TclError:
            return None

    def on_page_mousewheel_linux(self, event):
        try:
            widget = self.r.winfo_containing(event.x_root, event.y_root)
            if widget is None or widget.winfo_toplevel() is not self.r:
                return None
            if widget.winfo_class() in {"TCombobox", "Listbox", "Text", "TEntry", "Entry", "Scrollbar"}:
                return None
            box = self.page_canvas.bbox("all")
            if not box or box[3] - box[1] <= self.page_canvas.winfo_height():
                return None
            self.page_canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
            self.hide_suggestions()
            return "break"
        except tk.TclError:
            return None

    def set_export_controls_enabled(self, enabled):
        for widget, normal_state in self.export_controls:
            try:
                widget.configure(state=normal_state if enabled else "disabled")
            except tk.TclError:
                pass

    def update_page_scrollregion(self, _event=None):
        try:
            self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))
            box = self.page_canvas.bbox("all")
            if not box:
                return
            content_height = box[3] - box[1]
            view_height = self.page_canvas.winfo_height()
            if content_height > view_height + 4:
                if not self.page_scrollbar.winfo_manager():
                    self.page_scrollbar.pack(side="right", fill="y")
            elif content_height < view_height - 8:
                if self.page_scrollbar.winfo_manager():
                    self.page_scrollbar.pack_forget()
                self.page_canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def on_root_configure(self, event=None):
        # A symbol popup is a separate borderless window; move it along with
        # the main window and re-clamp it when the main window is resized.
        if event is not None and event.widget is not self.r:
            return
        try:
            if self.sym_popup is not None and self.sym_popup.winfo_viewable():
                self.position_suggestions()
        except (tk.TclError, AttributeError):
            pass

    def field(self, parent, label, variable, row, col, values=None, span=1, key=None):
        field_frame = ttk.Frame(parent, style="Card.TFrame")
        field_frame.grid(row=row, column=col, columnspan=span, sticky="ew",
                         padx=(0 if col == 0 else 9, 8), pady=(0, 12))
        ttk.Label(field_frame, text=label, style="Muted.TLabel").pack(anchor="w", pady=(0, 5))

        if key == "symbol":
            # A plain Entry keeps keyboard focus while typing. Suggestions live in a
            # separate popup, so changing the filtered list never interrupts typing.
            widget = ttk.Entry(field_frame, textvariable=variable)
            self.sym_entry = widget
            # The StringVar trace handles text changes reliably, including paste.
            widget.bind("<FocusIn>", self.on_symbol_focus)
            widget.bind("<Button-1>", self.on_symbol_click, add="+")
            widget.bind("<FocusOut>", self.schedule_hide_suggestions)
            widget.bind("<Down>", self.move_suggestion_selection)
            widget.bind("<Up>", self.move_suggestion_selection)
            widget.bind("<Return>", self.accept_suggestion)
            widget.bind("<Escape>", self.dismiss_suggestions)
            widget.pack(fill="x")
            self.sym_popup = None
            self.sym_listbox = None
            self.sym_status = ttk.Label(
                field_frame, text="Loading symbols…", style="Muted.TLabel", font=("Segoe UI", 8)
            )
            self.sym_status.pack(anchor="w", pady=(4, 0))
        elif key in ("date_start", "date_end"):
            date_row = ttk.Frame(field_frame, style="Card.TFrame")
            date_row.pack(fill="x")
            date_row.columnconfigure(0, weight=1)
            widget = ttk.Entry(date_row, textvariable=variable)
            widget.grid(row=0, column=0, sticky="ew", padx=(0, 5))
            calendar_button = ttk.Button(
                date_row, text="▦", width=3, style="Secondary.TButton",
                command=lambda v=variable, a=date_row: self.open_calendar(v, a),
            )
            calendar_button.grid(row=0, column=1, sticky="ns")
            self.export_controls.append((calendar_button, "normal"))
            widget.bind("<FocusOut>", lambda _event, v=variable: self.normalize_date(v))
            self.date_entries[key] = widget
        elif values is not None:
            widget = ttk.Combobox(field_frame, textvariable=variable, values=values, state="readonly")
            widget.pack(fill="x")
            self.style_combobox_popup(widget)
        else:
            widget = ttk.Entry(field_frame, textvariable=variable)
            widget.pack(fill="x")
        self.export_controls.append((widget, str(widget.cget("state") or "normal")))

    def style_combobox_popup(self, widget):
        """Apply the dark palette to the list and scrollbar inside a ttk popup.

        Tk creates the popup lazily through its ttk Tcl helper. Styling it here
        avoids replacing the existing Combobox behavior or changing the UI flow.
        If a platform's Tk build uses different internals, leave its default
        popup intact rather than preventing the application from starting.
        """
        try:
            popup = str(self.r.tk.call("ttk::combobox::PopdownWindow", str(widget)))
            self.r.tk.call(popup, "configure", "-background", BORDER, "-borderwidth", 0)
            listbox = f"{popup}.f.l"
            self.r.tk.call(
                listbox, "configure",
                "-background", INNER,
                "-foreground", FG,
                "-selectbackground", ACCENT,
                "-selectforeground", "#07101f",
                "-highlightbackground", BORDER,
                "-highlightcolor", ACCENT,
                "-highlightthickness", 1,
                "-borderwidth", 0,
                "-selectborderwidth", 0,
                "-activestyle", "none",
                "-font", ("Segoe UI", 10),
            )
        except (tk.TclError, RuntimeError):
            # Combobox popdown internals can differ between Tk versions.
            # The normal combobox remains fully functional if styling isn't available.
            return

    def say(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", datetime.now().strftime("%H:%M:%S") + "  " + str(message) + "\n")
        # Avoid unbounded text-widget growth over long sessions.
        excess = int(self.log.index("end-1c").split(".")[0]) - self._log_max_lines
        if excess > 0:
            self.log.delete("1.0", f"{excess + 1}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def open_calendar(self, variable, anchor=None):
        """Reuse the existing date picker instead of stacking modal popups."""
        try:
            if self.calendar_popup is not None and self.calendar_popup.window.winfo_exists():
                self.calendar_popup.variable = variable
                self.calendar_popup.anchor = anchor
                try:
                    selected = self.parse_date(variable.get())
                    self.calendar_popup.year, self.calendar_popup.month = selected.year, selected.month
                    self.calendar_popup.render_days()
                except ValueError:
                    pass
                self.calendar_popup.window.lift()
                self.calendar_popup.position_window()
                self.calendar_popup.window.focus_set()
                return
        except tk.TclError:
            self.calendar_popup = None
        self.calendar_popup = CalendarPopup(self, variable, anchor)

    def on_close(self):
        if self.busy:
            if not messagebox.askyesno(
                "Export in progress",
                "Stop the export if it is still running, then close? An incomplete export will be discarded "
                "and an existing CSV will be preserved. If the final CSV has already been written, it will be kept.",
                parent=self.r,
            ):
                return
            self.close_after_export = True
            self.cancel_export()
            return
        if not self.busy and self.refresh_in_progress and not messagebox.askyesno(
            "Symbol refresh in progress",
            "Symbol loading is still running. Close the application anyway?",
            parent=self.r,
        ):
            return
        self.r.destroy()

    def cancel_export(self):
        if not self.busy:
            return
        with self.export_state_lock:
            if self.export_committed:
                self.cancel_btn.configure(state="disabled")
                self.progress_label.configure(text="CSV already saved · finishing the export report…")
                self.say("The CSV was already saved safely; cancellation was too late to undo the completed export.")
                return
            if self.cancel_event.is_set():
                return
            self.cancel_event.set()
        self.cancel_btn.configure(state="disabled")
        self.progress_label.configure(text="Cancellation requested · waiting for the current MT5 request…")
        self.say("Cancellation requested. Waiting for the current MT5 request to finish safely…")

    def parse_date(self, value):
        value = value.strip()
        for fmt in ("%d.%m.%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                pass
        raise ValueError("Invalid date.")

    def normalize_date(self, variable):
        try:
            variable.set(self.parse_date(variable.get()).strftime("%d.%m.%Y"))
        except ValueError:
            # Leave incomplete typing alone; validation will explain it on export.
            pass

    def on_symbol_value_changed(self, *_trace_args):
        """Update suggestions on every actual text change, not just key events."""
        current = self.symbol.get()
        if current == self._symbol_last_value:
            return
        self._symbol_last_value = current
        self._symbol_committed = False
        self.filter_symbols(show_all=True)

    def on_symbol_focus(self, _event=None):
        # Keep a just-committed choice closed when focus is restored after a click.
        # On ordinary focus, show useful suggestions immediately, even for an
        # empty query (limited to the first 12 names rather than all 800+).
        if self._symbol_committed:
            return
        self.filter_symbols(show_all=True)

    def on_symbol_click(self, _event=None):
        # Clicking the field again opens the matching options even if a symbol
        # had already been committed. Typing remains in the Entry throughout.
        self._symbol_committed = False
        self.filter_symbols(show_all=True)
        return None

    def filter_symbols(self, event=None, show_all=False):
        if event and getattr(event, "keysym", None) in {"Up", "Down", "Return", "Escape"}:
            return
        query_text = self.symbol.get().strip()
        query = query_text.casefold()
        if not query:
            if show_all and self.syms:
                matches = self.syms[:12]
                self.sym_status.configure(
                    text=f"Showing first {len(matches)} of {len(self.syms)} symbols · type to filter"
                )
                self.show_suggestions(matches)
            else:
                self.hide_suggestions()
                self.sym_status.configure(text=f"{len(self.syms)} symbols loaded · type to search")
            return

        # Prefer names starting with the query, then include substring matches
        # for broker-specific prefixes/suffixes such as m.EURUSD.a.
        starts = [name for name in self.syms if name.casefold().startswith(query)]
        contains = [name for name in self.syms if query in name.casefold() and not name.casefold().startswith(query)]
        matches = (starts + contains)[:12]
        self.sym_status.configure(
            text=f"Showing {len(matches)} suggestions for “{query_text}”"
            if matches else "No loaded symbol matches. You can still enter a symbol manually."
        )
        if not matches:
            self.hide_suggestions()
            return
        self.show_suggestions(matches)

    def show_suggestions(self, matches):
        if self.sym_popup is None or not self.sym_popup.winfo_exists():
            self.sym_popup = tk.Toplevel(self.r)
            self.sym_popup.withdraw()
            self.sym_popup.overrideredirect(True)
            self.sym_popup.configure(bg=BORDER)
            popup_body = tk.Frame(self.sym_popup, bg=BORDER, bd=0, highlightthickness=0)
            popup_body.pack(fill="both", expand=True, padx=1, pady=1)
            self.sym_listbox = tk.Listbox(
                popup_body, bg=INNER, fg=FG, selectbackground=ACCENT,
                selectforeground="#07101f", activestyle="none", relief="flat",
                highlightthickness=1, highlightbackground=BORDER,
                font=("Segoe UI", 10), height=min(8, len(matches)), width=36,
            )
            self.sym_popup_scrollbar = ttk.Scrollbar(
                popup_body, orient="vertical", command=self.sym_listbox.yview,
                style="Vertical.TScrollbar",
            )
            self.sym_listbox.configure(yscrollcommand=self.sym_popup_scrollbar.set)
            self.sym_listbox.pack(side="left", fill="both", expand=True)
            self.sym_popup_scrollbar.pack(side="right", fill="y")
            self.sym_listbox.bind("<ButtonRelease-1>", self.choose_suggestion)
            self.sym_listbox.bind("<Return>", self.choose_suggestion)
            self.sym_listbox.bind("<Escape>", self.dismiss_suggestions)
        self.sym_listbox.delete(0, "end")
        for name in matches:
            self.sym_listbox.insert("end", name)
        self.sym_listbox.configure(height=min(8, len(matches)))
        if len(matches) > 8:
            if not self.sym_popup_scrollbar.winfo_manager():
                self.sym_popup_scrollbar.pack(side="right", fill="y")
        else:
            self.sym_popup_scrollbar.pack_forget()
        self.sym_popup.update_idletasks()
        self.position_suggestions()
        self.sym_popup.deiconify()
        self.sym_popup.lift()

    def position_suggestions(self):
        """Position suggestions below the field, or above it near screen edges."""
        if not self.sym_popup or not self.sym_entry.winfo_exists():
            return
        try:
            self.sym_popup.update_idletasks()
            vx = self.r.winfo_vrootx()
            vy = self.r.winfo_vrooty()
            vw = max(1, self.r.winfo_vrootwidth())
            vh = max(1, self.r.winfo_vrootheight())
            desired_width = max(self.sym_entry.winfo_width(), self.sym_popup.winfo_reqwidth(), 260)
            width = min(desired_width, max(220, vw - 16))
            height = self.sym_popup.winfo_reqheight()
            entry_x = self.sym_entry.winfo_rootx()
            entry_y = self.sym_entry.winfo_rooty()
            x = max(vx + 4, min(entry_x, vx + vw - width - 4))
            y_below = entry_y + self.sym_entry.winfo_height()
            y = y_below if y_below + height <= vy + vh - 8 else entry_y - height
            y = max(vy + 4, min(y, vy + vh - height - 4))
            self.sym_popup.geometry(f"{width}x{height}+{x}+{y}")
        except tk.TclError:
            return

    def schedule_hide_suggestions(self, _event=None):
        self.r.after(180, self.hide_suggestions_if_unfocused)

    def hide_suggestions_if_unfocused(self):
        try:
            focused = self.r.focus_get()
            if focused in (self.sym_entry, self.sym_listbox):
                return
        except tk.TclError:
            pass
        self.hide_suggestions()

    def hide_suggestions(self, _event=None):
        if self.sym_popup is not None:
            try:
                self.sym_popup.withdraw()
            except tk.TclError:
                pass
        return "break" if _event is not None else None

    def dismiss_suggestions(self, _event=None):
        self._symbol_committed = True
        self.hide_suggestions()
        self.sym_entry.focus_set()
        return "break"

    def move_suggestion_selection(self, event=None):
        if not self.sym_popup or not self.sym_popup.winfo_viewable() or not self.sym_listbox.size():
            self.filter_symbols(show_all=True)
        if self.sym_popup and self.sym_popup.winfo_viewable() and self.sym_listbox.size():
            current = self.sym_listbox.curselection()
            index = current[0] if current else (-1 if event and event.keysym == "Down" else self.sym_listbox.size())
            index = max(0, min(self.sym_listbox.size() - 1, index + (1 if event and event.keysym == "Down" else -1)))
            self.sym_listbox.selection_clear(0, "end")
            self.sym_listbox.selection_set(index)
            self.sym_listbox.activate(index)
            self.sym_listbox.see(index)
        return "break"

    def accept_suggestion(self, _event=None):
        if self.sym_popup and self.sym_popup.winfo_viewable() and self.sym_listbox.size():
            selected = self.sym_listbox.curselection()
            if selected:
                self._select_symbol(self.sym_listbox.get(selected[0]))
                return "break"
            # If the typed name is an exact match, Enter confirms it even when the
            # user has not navigated into the suggestion list.
            typed = self.symbol.get().strip().casefold()
            for index in range(self.sym_listbox.size()):
                candidate = self.sym_listbox.get(index)
                if candidate.casefold() == typed:
                    self._select_symbol(candidate)
                    return "break"
            # Preserve a manually entered name if it is not an exact match; do
            # not silently replace it with a merely similar suggestion.
            self._symbol_committed = True
            self.hide_suggestions()
            return "break"
        return None

    def choose_suggestion(self, event=None):
        if event and event.widget == self.sym_listbox:
            if event.type == tk.EventType.ButtonRelease:
                index = self.sym_listbox.nearest(event.y)
            else:
                selected = self.sym_listbox.curselection()
                index = selected[0] if selected else -1
            if 0 <= index < self.sym_listbox.size():
                self._select_symbol(self.sym_listbox.get(index))
        return "break"

    def _select_symbol(self, name):
        """Commit a suggestion, close the popup, and keep the Entry usable."""
        self._symbol_committed = True
        # Set this before StringVar.set() so its trace recognizes a selection as
        # programmatic confirmation rather than new user input.
        self._symbol_last_value = name
        self.symbol.set(name)
        self.hide_suggestions()
        self.sym_entry.focus_set()
        self.sym_entry.icursor("end")

    def poll(self):
        close_now = False
        try:
            while True:
                kind, value = self.q.get_nowait()
                if kind == "log":
                    self.say(value)
                elif kind == "symbols":
                    self.syms = value
                    current = self.symbol.get().strip()
                    if current and not self._symbol_committed:
                        self.filter_symbols()
                    else:
                        self.sym_status.configure(text=f"Loaded {len(value)} symbols · type to search")
                    self.say(f"Loaded {len(value)} symbols.")
                elif kind == "progress":
                    self.pct.set(value)
                elif kind == "progress_detail":
                    self.progress_label.configure(text=value)
                elif kind == "refresh_error":
                    self.say("Could not refresh symbols: " + value)
                    self.sym_status.configure(text="Could not load symbols · enter a name manually or retry")
                    messagebox.showerror("Symbol refresh failed", value)
                elif kind == "refresh_finished":
                    self.refresh_in_progress = False
                    if not self.busy:
                        self.btn.configure(state="normal")
                        self.refresh_btn.configure(state="normal")
                elif kind in ("done", "error", "cancelled"):
                    self.busy = False
                    self.btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                    self.set_export_controls_enabled(True)
                    if not self.refresh_in_progress:
                        self.refresh_btn.configure(state="normal")
                    if kind == "done":
                        self.pct.set(100)
                        self.progress_label.configure(text="Export complete.")
                        self.say(value)
                        if not self.close_after_export:
                            messagebox.showinfo("Export complete", value)
                    elif kind == "cancelled":
                        self.pct.set(0)
                        self.progress_label.configure(text="Export cancelled.")
                        self.say("Export cancelled. Incomplete temporary data was discarded; existing CSV files were preserved.")
                    else:
                        self.progress_label.configure(text="Export failed.")
                        self.say("ERROR: " + value)
                        if not self.close_after_export:
                            messagebox.showerror("Export failed", value)
                    if self.close_after_export:
                        close_now = True
        except queue.Empty:
            pass
        if close_now:
            try:
                self.r.destroy()
            except tk.TclError:
                pass
            return
        try:
            self.r.after(100, self.poll)
        except tk.TclError:
            pass

    def connect(self):
        import MetaTrader5 as mt5
        if not mt5.initialize():
            raise RuntimeError(
                f"MT5.initialize() failed: {mt5.last_error()}. Open the terminal and check that you are logged in."
            )
        return mt5

    def refresh(self):
        if self.refresh_in_progress or self.busy:
            return
        self.refresh_in_progress = True
        self.btn.configure(state="disabled")
        self.refresh_btn.configure(state="disabled")

        def work():
            try:
                with self.mt5_lock:
                    mt = None
                    try:
                        mt = self.connect()
                        symbols = mt.symbols_get()
                        if symbols is None:
                            raise RuntimeError(f"Could not load symbols: {mt.last_error()}")
                        self.q.put(("symbols", sorted(item.name for item in symbols)))
                    finally:
                        if mt:
                            try:
                                mt.shutdown()
                            except Exception:
                                pass
            except Exception as exc:
                self.q.put(("refresh_error", str(exc)))
            finally:
                self.q.put(("refresh_finished", None))
        threading.Thread(target=work, daemon=True).start()

    def pick(self):
        folder_text = self.folder.get().strip()
        current = Path(folder_text).expanduser() if folder_text else None
        initialdir = str(current if current and current.is_dir() else Path.home())
        directory = filedialog.askdirectory(initialdir=initialdir, parent=self.r)
        if directory:
            self.folder.set(directory)

    def open_folder(self):
        try:
            folder_text = self.folder.get().strip()
            if not folder_text:
                raise ValueError("Choose an output folder first.")
            path = Path(folder_text).expanduser()
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            messagebox.showerror("Could not open folder", str(exc))

    def build_output_path(self, config):
        filename = config["name"] or (
            f"{config['symbol']}_{config['a']}_{config['b']}_"
            f"{'ticks' if config['kind'] == 'Tick data' else config['kind'].lower().replace(' ', '') + '_' + config['tf']}"
        )
        filename = re.sub(r"[<>:\"/\\|?*\x00-\x1f]+", "_", filename)
        # Unicode names (including accents) are valid on Windows; only strip
        # characters that the filesystem actually disallows.
        filename = filename.strip(" .") or "mt5_export"
        if not filename.lower().endswith(".csv"):
            filename += ".csv"
        # Windows reserves these names even when followed by an extension.
        device_name = filename.split(".", 1)[0].strip(" .").upper()
        if device_name in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} or re.fullmatch(r"(?:COM|LPT)[1-9]", device_name):
            filename = f"_{filename}"
        # Keep room for the folder path on typical Windows installations.
        stem, suffix = os.path.splitext(filename)
        if len(filename) > 160:
            filename = stem[:160 - len(suffix)] + suffix
        return config["folder"] / filename

    def start_export(self):
        if self.busy or self.refresh_in_progress:
            return
        today_utc = datetime.now(timezone.utc).date()
        try:
            start_date = self.parse_date(self.start.get())
            end_date = self.parse_date(self.end.get())
            self.start.set(start_date.strftime("%d.%m.%Y"))
            self.end.set(end_date.strftime("%d.%m.%Y"))
            if end_date < start_date:
                raise ValueError("The end date must be on or after the start date.")
            if end_date > today_utc:
                raise ValueError("The end date cannot be in the future (UTC).")
            if start_date > today_utc:
                raise ValueError("The start date cannot be in the future (UTC).")
            symbol = self.symbol.get().strip()
            if not symbol:
                raise ValueError("Select or enter a symbol.")
            folder_text = self.folder.get().strip()
            if not folder_text:
                raise ValueError("Choose an output folder.")
            folder = Path(folder_text).expanduser()
            if folder.exists() and not folder.is_dir():
                raise ValueError("The output location exists but is not a folder.")
            config = {
                "symbol": symbol, "a": start_date, "b": end_date,
                "kind": self.kind.get(), "tf": self.tf.get(),
                "name": self.name.get().strip(), "folder": folder,
            }
            output_path = self.build_output_path(config)
            overwrite_confirmed = False
            if output_path.exists():
                if not messagebox.askyesno(
                    "File already exists",
                    f"This file already exists:\n\n{output_path}\n\nOverwrite it?",
                    parent=self.r,
                ):
                    self.say("Export cancelled; the existing file was not changed.")
                    return
                overwrite_confirmed = True
            config["output_path"] = output_path
            config["overwrite_confirmed"] = overwrite_confirmed
        except Exception as exc:
            messagebox.showerror(
                "Invalid settings",
                f"{exc}\n\nEnter a date such as 01.01.2020 or choose it using the calendar.",
                parent=self.r,
            )
            return

        self.busy = True
        self.cancel_event.clear()
        with self.export_state_lock:
            self.export_committed = False
        self.close_after_export = False
        self.hide_suggestions()
        self.btn.configure(state="disabled")
        self.refresh_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.set_export_controls_enabled(False)
        self.pct.set(0)
        self.progress_label.configure(text="Connecting to MetaTrader 5…")
        threading.Thread(target=self.export, args=(config,), daemon=True).start()

    @staticmethod
    def csv_value(column, item):
        value = item[column]
        if column == "time":
            return datetime.fromtimestamp(int(value), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if column == "time_msc":
            return datetime.fromtimestamp(int(value) / 1000, timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%f"
            )[:-3] + "Z"
        if hasattr(value, "item"):
            return value.item()
        return value

    def export(self, config):
        try:
            with self.mt5_lock:
                self.check_cancelled()
                mt = self.connect()
                try:
                    self._export_connected(mt, config)
                finally:
                    try:
                        mt.shutdown()
                    except Exception:
                        pass
        except ExportCancelled:
            self.q.put(("cancelled", None))
        except Exception as exc:
            if self.cancel_event.is_set():
                self.q.put(("cancelled", None))
            else:
                self.q.put(("error", str(exc)))

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise ExportCancelled("The export was cancelled by the user.")

    @staticmethod
    def validate_result_columns(result, expected, data_label):
        """Fail clearly if MT5 ever returns a nonstandard structured array."""
        names = getattr(getattr(result, "dtype", None), "names", None)
        if names is None and len(result):
            raise RuntimeError(
                f"MetaTrader 5 returned an unexpected {data_label} data format. "
                "The export was stopped rather than writing potentially corrupted data."
            )
        if names is not None:
            missing = [name for name in expected if name not in names]
            if missing:
                raise RuntimeError(
                    f"MetaTrader 5 returned unexpected {data_label} fields. Missing: {', '.join(missing)}."
                )

    @staticmethod
    def commit_export_file(temp_path, output_path, overwrite_confirmed):
        """Publish a completed CSV atomically without silently clobbering a new file."""
        if overwrite_confirmed:
            os.replace(temp_path, output_path)
            return
        if os.name == "nt":
            # Windows os.rename fails when the destination already exists,
            # providing atomic no-overwrite behavior on the target platform.
            os.rename(temp_path, output_path)
            return
        # On other platforms, atomically create a hard link only if the target
        # name is still free. Both paths are in the same directory/filesystem.
        os.link(temp_path, output_path)
        temp_path.unlink()

    def _export_connected(self, mt, config):
        self.check_cancelled()
        symbol = config["symbol"]
        if not mt.symbol_select(symbol, True):
            raise RuntimeError(f"Could not select symbol {symbol}: {mt.last_error()}")

        start = datetime.combine(config["a"], time.min, tzinfo=timezone.utc)
        end = datetime.combine(config["b"] + timedelta(days=1), time.min, tzinfo=timezone.utc)
        self.q.put(("log", f"Request: {symbol}, {config['a']} to {config['b']} UTC, {config['kind']}."))
        output_path = config["output_path"]
        if output_path.exists() and not config.get("overwrite_confirmed", False):
            raise FileExistsError(
                f"The destination file already exists and overwrite was not confirmed:\n{output_path}"
            )
        # A unique same-directory temporary name prevents two app instances
        # exporting the same target from writing to the same .part file.
        temp_path = output_path.with_name(
            f".{output_path.name}.{os.getpid()}.{uuid.uuid4().hex}.part"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if config["kind"] == "Tick data":
            cols = ["time", "time_msc", "bid", "ask", "last", "volume", "volume_real", "flags"]
        else:
            try:
                cols = {
                    "OHLC": ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"],
                    "Open prices": ["time", "open"],
                    "Close prices": ["time", "close"],
                }[config["kind"]]
            except KeyError:
                raise ValueError(f"Unsupported data type: {config['kind']}") from None

        record_count = 0
        first_timestamp = None
        last_timestamp = None
        empty_bar_chunks = []
        empty_tick_chunks = []
        total_seconds = (end - start).total_seconds()

        try:
            with temp_path.open("w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(cols)

                if config["kind"] == "Tick data":
                    current = start
                    last_tick_timestamp = None
                    while current < end:
                        self.check_cancelled()
                        next_time = min(end, current + timedelta(days=1))
                        # Query the boundary too, then enforce [current, next_time)
                        # using millisecond timestamps. This avoids dropping the
                        # final millisecond of a day and prevents boundary overlap.
                        result = mt.copy_ticks_range(
                            symbol, current, next_time, mt.COPY_TICKS_ALL
                        )
                        if result is None:
                            raise RuntimeError(
                                f"MetaTrader 5 failed to return tick data for {current.date()}. "
                                f"MT5 error: {mt.last_error()}"
                            )
                        self.validate_result_columns(result, cols, "tick-data")
                        lower_ms = int(current.timestamp() * 1000)
                        upper_ms = int(next_time.timestamp() * 1000)
                        chunk_count = 0
                        if result is not None and len(result):
                            for item in result:
                                stamp_ms = int(item["time_msc"])
                                if stamp_ms < lower_ms or stamp_ms >= upper_ms:
                                    continue
                                stamp_s = stamp_ms / 1000
                                if last_tick_timestamp is not None and stamp_ms < last_tick_timestamp:
                                    raise RuntimeError(
                                        "MT5 returned tick records out of chronological order. "
                                        "The export was stopped to avoid creating a misleading CSV."
                                    )
                                # Multiple legitimate ticks can share the same
                                # millisecond; preserve them without de-duplication.
                                last_tick_timestamp = stamp_ms
                                if first_timestamp is None:
                                    first_timestamp = stamp_s
                                last_timestamp = stamp_s
                                writer.writerow([self.csv_value(column, item) for column in cols])
                                record_count += 1
                                chunk_count += 1
                                if record_count % 10000 == 0:
                                    self.check_cancelled()
                        if chunk_count == 0:
                            empty_tick_chunks.append(current.date())
                        current = next_time
                        self.q.put(("progress", min(90, (current - start).total_seconds() / total_seconds * 90)))
                        self.q.put(("progress_detail", f"Tick data · through {current.date()} · {record_count:,} records"))
                else:
                    timeframe = getattr(mt, TFS[config["tf"]], None)
                    if timeframe is None:
                        raise ValueError(f"Unsupported timeframe: {config['tf']}")
                    current = start
                    last_bar_timestamp = None
                    while current < end:
                        self.check_cancelled()
                        next_time = min(end, current + timedelta(days=31))
                        result = mt.copy_rates_range(
                            symbol, timeframe, current, next_time
                        )
                        if result is None:
                            raise RuntimeError(
                                f"MetaTrader 5 failed to return bar data for {current.date()} to "
                                f"{(next_time - timedelta(seconds=1)).date()}. "
                                f"MT5 error: {mt.last_error()}"
                            )
                        self.validate_result_columns(result, cols, "bar-data")
                        lower_s = int(current.timestamp())
                        upper_s = int(next_time.timestamp())
                        chunk_count = 0
                        if len(result):
                            for item in result:
                                stamp_s = int(item["time"])
                                if stamp_s < lower_s or stamp_s >= upper_s:
                                    continue
                                # A bar timeframe has at most one bar per opening
                                # timestamp. A duplicate or out-of-order time is
                                # treated as a data-integrity error, not silently dropped.
                                if last_bar_timestamp is not None and stamp_s <= last_bar_timestamp:
                                    raise RuntimeError(
                                        "MT5 returned duplicate or out-of-order bar timestamps. "
                                        "The export was stopped to avoid creating a misleading CSV."
                                    )
                                if first_timestamp is None:
                                    first_timestamp = stamp_s
                                last_timestamp = stamp_s
                                last_bar_timestamp = stamp_s
                                writer.writerow([self.csv_value(column, item) for column in cols])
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
                        raise RuntimeError(
                            "No tick records were returned for the selected range. Check the symbol, "
                            f"broker history, and MT5 connection. MT5: {mt.last_error()}"
                        )
                    raise RuntimeError(
                        "No bars were returned for the selected range. Check your broker history and "
                        "Tools > Options > Charts > Max. bars in chart. "
                        f"MT5: {mt.last_error()}"
                    )

            # Re-check after the buffered file has closed: a cancel or competing
            # output creation may have happened while the file was being closed.
            with self.export_state_lock:
                self.check_cancelled()
                if output_path.exists() and not config.get("overwrite_confirmed", False):
                    raise FileExistsError(
                        f"The destination file appeared during this export and was not overwritten:\n{output_path}\n"
                        "Choose a different file name or confirm overwrite in a new export."
                    )
                # Publish only after a complete successful write. The no-overwrite
                # path also protects against two application instances racing for
                # the same destination filename. The lock coordinates this commit
                # with a user's cancellation request, so cancellation cannot race
                # with the final rename and report the wrong outcome.
                self.commit_export_file(
                    temp_path, output_path, config.get("overwrite_confirmed", False)
                )
                self.export_committed = True
        except Exception:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

        first = datetime.fromtimestamp(first_timestamp, timezone.utc)
        last = datetime.fromtimestamp(last_timestamp, timezone.utc)
        warnings = []
        if first.date() > config["a"]:
            warnings.append(
                f"first returned record is {first.date()}, later than requested start; "
                "the market may have been closed or earlier history may be unavailable"
            )
        if last.date() < config["b"]:
            warnings.append(
                f"last returned record is {last.date()}, earlier than requested end; "
                "the market may have been closed or later history may be unavailable"
            )
        if empty_bar_chunks:
            preview = ", ".join(
                f"{a}–{b}" if a != b else str(a)
                for a, b in empty_bar_chunks[:3]
            )
            suffix = "…" if len(empty_bar_chunks) > 3 else ""
            warnings.append(
                f"no bars were returned in {len(empty_bar_chunks)} bar-download chunk(s) (up to 31 days) "
                f"({preview}{suffix}); check for missing broker history"
            )
        if empty_tick_chunks:
            preview = ", ".join(str(day) for day in empty_tick_chunks[:5])
            suffix = "…" if len(empty_tick_chunks) > 5 else ""
            warnings.append(
                f"no ticks were returned on {len(empty_tick_chunks)} requested day(s) "
                f"({preview}{suffix}); weekends, market closures, and missing history can all cause this"
            )

        report = (
            f"File: {output_path}\nRecords: {record_count:,}\n"
            f"Requested: {config['a']} to {config['b']} UTC\n"
            f"Data returned: {first:%Y-%m-%d %H:%M:%S} to {last:%Y-%m-%d %H:%M:%S} UTC"
        )
        if warnings:
            report += "\nWARNING: " + "; ".join(warnings) + "."
        self.q.put(("progress", 100))
        self.q.put(("done", report))


def runtime_self_test():
    """Check that the bundled NumPy runtime and MetaTrader5 extension can load."""
    import numpy as np
    import MetaTrader5 as mt5

    probe = np.asarray((1, 2, 3), dtype=np.int64)
    if int(probe.sum()) != 6:
        raise RuntimeError("NumPy runtime self-test returned an unexpected result.")
    return str(np.__version__)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            numpy_version = runtime_self_test()
        except Exception as exc:
            if sys.stderr is not None:
                print(f"Runtime self-test failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            raise SystemExit(1) from exc
        if sys.stdout is not None:
            print(f"Runtime self-test passed: NumPy {numpy_version}; MetaTrader5 import OK")
        raise SystemExit(0)

    root = tk.Tk()
    app = App(root)
    root.mainloop()
