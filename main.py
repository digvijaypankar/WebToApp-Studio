"""
main.py — WebToApp Studio
Median.co-inspired desktop studio: Paste a URL → Preview → Build & Download APK.

Run:  python main.py
Exe:  dist\\WebToAppBuilder.exe  (see build_exe.bat)
"""

import os
import queue
import re
import shutil
import sys
import threading
import urllib.parse
import webbrowser

import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

from builder import AppBuilder, check_dependencies
from icon_generator import validate_icon


# ──────────────────────────────────────────────────────────────
# Median-inspired Dark Studio Palette
# ──────────────────────────────────────────────────────────────

BG_APP      = "#121216"   # Deep studio canvas
BG_CARD     = "#1B1B22"   # Elevated card surface
BG_INPUT    = "#24242E"   # Input / recessed surface
BORDER      = "#2E2E3A"   # Subtle 1px divider
TEXT_PRI    = "#F2F0EE"   # Median white
TEXT_SEC    = "#9898A6"   # Muted label
ACCENT      = "#4299ED"   # Median blue
ACCENT_HOV  = "#5BA8F5"   # Hover blue
PINK        = "#F567F0"   # Median pink highlight
SUCCESS     = "#22C55E"   # Ready / built green
WARN        = "#F59E0B"   # Warning amber
ERR         = "#EF4444"   # Error red


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# ──────────────────────────────────────────────────────────────
# Application
# ──────────────────────────────────────────────────────────────

class WebToAppStudio:
    VERSION = "2.1.0"

    def __init__(self, root):
        self.root = root
        self.root.title("WebToApp Studio — Turn any website into a native app")
        self.root.geometry("1040x760")
        self.root.minsize(920, 680)
        self.root.configure(bg=BG_APP)

        # ── state variables ───────────────────────────────────
        self.v_url      = tk.StringVar(value="https://")
        self.v_name     = tk.StringVar(value="My App")
        self.v_pkg      = tk.StringVar(value="com.webtoapp.myapp")
        self.v_icon     = tk.StringVar()
        self.v_color    = tk.StringVar(value="#4299ED")
        self.v_orient   = tk.StringVar(value="Auto / Responsive (All Screens)")
        self.v_clear    = tk.BooleanVar(value=False)
        self.v_camera   = tk.BooleanVar(value=True)
        self.v_pull     = tk.BooleanVar(value=True)
        self.v_back     = tk.BooleanVar(value=True)
        self.v_ios      = tk.BooleanVar(value=False)
        self.v_outdir   = tk.StringVar(value=os.path.join(_app_dir(), "WebToApp_Output"))
        self.v_progress = tk.DoubleVar(value=0.0)

        self.builder      = None
        self._thread      = None
        self._log_q       = queue.Queue()
        self._icon_tk     = None
        self._sim_icon_tk = None
        self._last_apk    = None
        self._active_tab  = "branding"
        self._name_edited = False
        self._pkg_edited  = False

        self._configure_ttk()
        self._build_layout()
        self._bind_live_updates()
        self._poll_log()

    # ── ttk styling ───────────────────────────────────────────

    def _configure_ttk(self):
        s = ttk.Style()
        for t in ("clam", "alt", "default"):
            if t in s.theme_names():
                s.theme_use(t)
                break

        s.configure("Studio.Horizontal.TProgressbar",
                    troughcolor=BG_INPUT, background=ACCENT,
                    borderwidth=0, thickness=6)
        s.configure("Studio.TCombobox",
                    fieldbackground=BG_INPUT, background=BG_CARD,
                    foreground=TEXT_PRI, arrowcolor=TEXT_PRI,
                    borderwidth=0, padding=6)
        s.map("Studio.TCombobox",
              fieldbackground=[("readonly", BG_INPUT)],
              foreground=[("readonly", TEXT_PRI)])

    # ── layout ────────────────────────────────────────────────

    def _build_layout(self):
        # 1. Top Navigation Header
        hdr = tk.Frame(self.root, bg=BG_CARD, height=56,
                       highlightbackground=BORDER, highlightthickness=1)
        hdr.pack(fill="x", side="top")
        hdr.pack_propagate(False)

        left_h = tk.Frame(hdr, bg=BG_CARD)
        left_h.pack(side="left", padx=20)
        tk.Label(left_h, text="⚡ WebToApp", font=("Segoe UI", 14, "bold"),
                 bg=BG_CARD, fg=TEXT_PRI).pack(side="left")
        tk.Label(left_h, text="STUDIO", font=("Segoe UI", 8, "bold"),
                 bg=ACCENT, fg="#FFFFFF", padx=6, pady=2).pack(side="left", padx=(8, 0))

        right_h = tk.Frame(hdr, bg=BG_CARD)
        right_h.pack(side="right", padx=20)

        self._pill_status = tk.Label(
            right_h, text="● Ready", font=("Segoe UI", 9, "bold"),
            bg=BG_INPUT, fg=SUCCESS, padx=10, pady=4,
        )
        self._pill_status.pack(side="left", padx=(0, 10))

        self._btn_flat(right_h, "Check SDK", self._dlg_deps).pack(side="left", padx=4)
        self._btn_flat(right_h, "Open Output", self._open_output).pack(side="left", padx=4)

        # 2. Hero URL Bar ("Enter any URL to build your app")
        hero = tk.Frame(self.root, bg=BG_CARD,
                        highlightbackground=BORDER, highlightthickness=1)
        hero.pack(fill="x", padx=20, pady=(16, 12))

        hero_in = tk.Frame(hero, bg=BG_CARD)
        hero_in.pack(fill="x", padx=18, pady=14)

        tk.Label(hero_in, text="Enter your website URL to build a native app",
                 font=("Segoe UI", 10, "bold"), bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w")

        url_row = tk.Frame(hero_in, bg=BG_CARD)
        url_row.pack(fill="x", pady=(8, 0))

        url_box = tk.Frame(url_row, bg=BG_INPUT,
                           highlightbackground=BORDER, highlightthickness=1)
        url_box.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self._url_entry = tk.Entry(
            url_box, textvariable=self.v_url,
            font=("Segoe UI", 12), bg=BG_INPUT, fg=TEXT_PRI,
            insertbackground=TEXT_PRI, relief="flat", bd=0,
        )
        self._url_entry.pack(fill="x", padx=12, pady=10)

        self._btn_build = tk.Button(
            url_row, text="🔨  Build & Download APK",
            font=("Segoe UI", 11, "bold"),
            bg=ACCENT, fg="#FFFFFF", activebackground=ACCENT_HOV,
            activeforeground="#FFFFFF", relief="flat", bd=0,
            padx=22, pady=10, cursor="hand2",
            command=self._on_build,
        )
        self._btn_build.pack(side="right")

        # 3. Main Split-Pane Studio (Left Config Tabs | Right Live Phone Simulator)
        body = tk.Frame(self.root, bg=BG_APP)
        body.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # Left Pane
        self._left = tk.Frame(body, bg=BG_CARD,
                              highlightbackground=BORDER, highlightthickness=1)
        self._left.pack(side="left", fill="both", expand=True, padx=(0, 14))

        # Tab Bar
        tab_bar = tk.Frame(self._left, bg=BG_CARD,
                           highlightbackground=BORDER, highlightthickness=1)
        tab_bar.pack(fill="x")

        self._tab_btns = {}
        for key, label in [
            ("branding", "1. App & Branding"),
            ("device",   "2. Device & Features"),
            ("console",  "3. Build Console"),
        ]:
            b = tk.Button(
                tab_bar, text=label, font=("Segoe UI", 10, "bold"),
                bg=BG_CARD, fg=TEXT_SEC, relief="flat", bd=0,
                padx=16, pady=11, cursor="hand2",
                activebackground=BG_INPUT, activeforeground=TEXT_PRI,
                command=lambda k=key: self._switch_tab(k),
            )
            b.pack(side="left")
            self._tab_btns[key] = b

        # Tab Content Container
        self._tab_container = tk.Frame(self._left, bg=BG_CARD)
        self._tab_container.pack(fill="both", expand=True, padx=20, pady=16)

        self._pages = {}
        self._build_tab_branding()
        self._build_tab_device()
        self._build_tab_console()
        self._switch_tab("branding")

        # Right Pane — Live Mobile Simulator + Quick Download Card
        right = tk.Frame(body, bg=BG_APP, width=300)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        sim_card = tk.Frame(right, bg=BG_CARD,
                            highlightbackground=BORDER, highlightthickness=1)
        sim_card.pack(fill="both", expand=True)

        tk.Label(sim_card, text="LIVE APP PREVIEW",
                 font=("Segoe UI", 8, "bold"), bg=BG_CARD, fg=TEXT_SEC).pack(pady=(12, 6))

        self._sim_canvas = tk.Canvas(
            sim_card, width=250, height=430,
            bg=BG_CARD, highlightthickness=0,
        )
        self._sim_canvas.pack(pady=(0, 8))

        # Download Card under Simulator
        dl_card = tk.Frame(right, bg=BG_CARD,
                           highlightbackground=BORDER, highlightthickness=1)
        dl_card.pack(fill="x", pady=(10, 0))

        self._btn_save = tk.Button(
            dl_card, text="💾  Save APK As …",
            font=("Segoe UI", 10, "bold"),
            bg=BG_INPUT, fg=TEXT_SEC, relief="flat", bd=0,
            padx=14, pady=10, state="disabled", cursor="hand2",
            command=self._save_apk,
        )
        self._btn_save.pack(fill="x", padx=12, pady=12)

        self._draw_simulator()

    # ── Tab 1: App & Branding ─────────────────────────────────

    def _build_tab_branding(self):
        p = tk.Frame(self._tab_container, bg=BG_CARD)
        self._pages["branding"] = p

        self._field(p, "App Name", self.v_name,
                    "Displayed under the app icon on the home screen.")
        self._field(p, "Package / Bundle ID", self.v_pkg,
                    "Unique reverse-DNS identifier (e.g. com.company.myapp).")

        # App Icon
        tk.Label(p, text="App Icon (.png)", font=("Segoe UI", 9, "bold"),
                 bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(12, 4))
        icon_row = tk.Frame(p, bg=BG_CARD)
        icon_row.pack(fill="x")

        self._icon_preview = tk.Label(
            icon_row, text="📱", font=("Segoe UI", 18),
            bg=BG_INPUT, fg=TEXT_SEC, width=4, height=2,
            highlightbackground=BORDER, highlightthickness=1,
        )
        self._icon_preview.pack(side="left", padx=(0, 12))

        icon_meta = tk.Frame(icon_row, bg=BG_CARD)
        icon_meta.pack(side="left", fill="x", expand=True)

        self._icon_status = tk.Label(
            icon_meta, text="Optional — 1024×1024 PNG recommended",
            font=("Segoe UI", 9), bg=BG_CARD, fg=TEXT_SEC, anchor="w",
        )
        self._icon_status.pack(fill="x", pady=(0, 6))

        btn_i = tk.Frame(icon_meta, bg=BG_CARD)
        btn_i.pack(anchor="w")
        self._btn_flat(btn_i, "Choose PNG Icon …", self._browse_icon,
                       accent=True).pack(side="left", padx=(0, 8))
        self._btn_flat(btn_i, "Clear", self._clear_icon).pack(side="left")

        # Theme Color
        tk.Label(p, text="Theme & Splash Color", font=("Segoe UI", 9, "bold"),
                 bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(16, 4))
        col_row = tk.Frame(p, bg=BG_CARD)
        col_row.pack(fill="x")

        self._swatch = tk.Label(
            col_row, width=4, bg=self.v_color.get(),
            highlightbackground=BORDER, highlightthickness=1,
        )
        self._swatch.pack(side="left", fill="y", padx=(0, 8))

        c_box = tk.Frame(col_row, bg=BG_INPUT,
                         highlightbackground=BORDER, highlightthickness=1)
        c_box.pack(side="left", padx=(0, 8))
        tk.Entry(c_box, textvariable=self.v_color, width=10,
                 font=("Consolas", 10), bg=BG_INPUT, fg=TEXT_PRI,
                 insertbackground=TEXT_PRI, relief="flat", bd=0).pack(padx=10, pady=6)

        self._btn_flat(col_row, "Pick Color …", self._pick_color).pack(side="left")

        # Output folder
        tk.Label(p, text="Output Folder", font=("Segoe UI", 9, "bold"),
                 bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(16, 4))
        out_row = tk.Frame(p, bg=BG_CARD)
        out_row.pack(fill="x")
        o_box = tk.Frame(out_row, bg=BG_INPUT,
                         highlightbackground=BORDER, highlightthickness=1)
        o_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Entry(o_box, textvariable=self.v_outdir,
                 font=("Segoe UI", 9), bg=BG_INPUT, fg=TEXT_PRI,
                 insertbackground=TEXT_PRI, relief="flat", bd=0).pack(
            fill="x", padx=10, pady=7)
        self._btn_flat(out_row, "Browse …", self._browse_out).pack(side="right")

    # ── Tab 2: Device & Features ──────────────────────────────

    def _build_tab_device(self):
        p = tk.Frame(self._tab_container, bg=BG_CARD)
        self._pages["device"] = p

        tk.Label(p, text="Screen Orientation & Responsiveness",
                 font=("Segoe UI", 9, "bold"), bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(0, 6))
        ttk.Combobox(
            p, textvariable=self.v_orient, state="readonly", width=36,
            style="Studio.TCombobox",
            values=["Auto / Responsive (All Screens)", "Portrait", "Landscape"],
        ).pack(anchor="w", pady=(0, 14))

        tk.Label(p, text="Native Capabilities",
                 font=("Segoe UI", 9, "bold"), bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(4, 6))

        self._toggle(p, "Camera & Microphone Access (WebRTC + <input capture>)", self.v_camera)
        self._toggle(p, "Pull-to-Refresh gesture (Android)", self.v_pull)
        self._toggle(p, "Hardware Back Button navigates WebView history", self.v_back)
        self._toggle(p, "Allow cleartext HTTP traffic (for local LAN / ERP URLs)", self.v_clear)

        tk.Frame(p, bg=BORDER, height=1).pack(fill="x", pady=14)

        tk.Label(p, text="Secondary Export",
                 font=("Segoe UI", 9, "bold"), bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(0, 6))
        self._toggle(p, "Also export iOS Xcode project (.zip + BUILD_IOS.md)", self.v_ios)

    # ── Tab 3: Build Console ──────────────────────────────────

    def _build_tab_console(self):
        p = tk.Frame(self._tab_container, bg=BG_CARD)
        self._pages["console"] = p

        top = tk.Frame(p, bg=BG_CARD)
        top.pack(fill="x", pady=(0, 8))

        self._status_lbl = tk.Label(
            top, text="Ready to build.", font=("Segoe UI", 9, "bold"),
            bg=BG_CARD, fg=TEXT_SEC, anchor="w",
        )
        self._status_lbl.pack(side="left", fill="x", expand=True)

        self._btn_cancel = self._btn_flat(top, "Cancel Build", self._on_cancel)
        self._btn_cancel.config(state="disabled")
        self._btn_cancel.pack(side="right")

        self._pbar = ttk.Progressbar(
            p, variable=self.v_progress, maximum=1.0,
            mode="determinate", style="Studio.Horizontal.TProgressbar",
        )
        self._pbar.pack(fill="x", pady=(0, 10))

        log_wrap = tk.Frame(p, bg="#0E0E11",
                            highlightbackground=BORDER, highlightthickness=1)
        log_wrap.pack(fill="both", expand=True)

        sb = ttk.Scrollbar(log_wrap)
        sb.pack(side="right", fill="y")

        self._log = tk.Text(
            log_wrap, wrap="word", font=("Consolas", 9),
            bg="#0E0E11", fg="#D4D4D8",
            insertbackground="#D4D4D8", selectbackground="#264F78",
            relief="flat", bd=0, padx=10, pady=10,
            yscrollcommand=sb.set, state="disabled",
        )
        self._log.pack(fill="both", expand=True)
        sb.config(command=self._log.yview)

        self._log.tag_configure("ok",   foreground="#4ADE80")
        self._log.tag_configure("err",  foreground="#F87171")
        self._log.tag_configure("warn", foreground="#FBBF24")
        self._log.tag_configure("info", foreground="#60A5FA")
        self._log.tag_configure("cmd",  foreground="#FB923C")

    # ── UI helpers ────────────────────────────────────────────

    def _switch_tab(self, key):
        self._active_tab = key
        for k, frame in self._pages.items():
            if k == key:
                frame.pack(fill="both", expand=True)
                self._tab_btns[k].config(fg=ACCENT, bg=BG_INPUT)
            else:
                frame.pack_forget()
                self._tab_btns[k].config(fg=TEXT_SEC, bg=BG_CARD)

    def _field(self, parent, label, var, hint=""):
        tk.Label(parent, text=label, font=("Segoe UI", 9, "bold"),
                 bg=BG_CARD, fg=TEXT_PRI).pack(anchor="w", pady=(8, 3))
        box = tk.Frame(parent, bg=BG_INPUT,
                       highlightbackground=BORDER, highlightthickness=1)
        box.pack(fill="x")
        e = tk.Entry(box, textvariable=var, font=("Segoe UI", 10),
                     bg=BG_INPUT, fg=TEXT_PRI, insertbackground=TEXT_PRI,
                     relief="flat", bd=0)
        e.pack(fill="x", padx=10, pady=7)
        if var is self.v_name:
            e.bind("<KeyPress>", lambda _: setattr(self, "_name_edited", True))
        elif var is self.v_pkg:
            e.bind("<KeyPress>", lambda _: setattr(self, "_pkg_edited", True))
        if hint:
            tk.Label(parent, text=hint, font=("Segoe UI", 8),
                     bg=BG_CARD, fg=TEXT_SEC).pack(anchor="w", pady=(2, 0))

    def _toggle(self, parent, text, var):
        cb = tk.Checkbutton(
            parent, text="  " + text, variable=var,
            font=("Segoe UI", 9), bg=BG_CARD, fg=TEXT_PRI,
            selectcolor=BG_INPUT, activebackground=BG_CARD,
            activeforeground=TEXT_PRI, highlightthickness=0,
            bd=0, anchor="w", cursor="hand2",
            command=self._draw_simulator,
        )
        cb.pack(fill="x", pady=4)

    @staticmethod
    def _btn_flat(parent, text, cmd, accent=False):
        bg = ACCENT if accent else BG_INPUT
        fg = "#FFFFFF" if accent else TEXT_PRI
        hov = ACCENT_HOV if accent else BORDER
        return tk.Button(
            parent, text=text, font=("Segoe UI", 9, "bold"),
            bg=bg, fg=fg, activebackground=hov, activeforeground=fg,
            relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
            command=cmd,
        )

    # ── live bindings & mobile simulator ──────────────────────

    def _bind_live_updates(self):
        self.v_url.trace_add("write", self._on_url_change)
        self.v_name.trace_add("write", self._on_name_change)
        self.v_color.trace_add("write", self._on_color_change)

    def _on_url_change(self, *_):
        url = self.v_url.get().strip()
        if not self._name_edited and len(url) > 8:
            try:
                host = urllib.parse.urlparse(url).hostname or ""
                if host:
                    parts = [p for p in host.split(".") if p not in ("www", "com", "net", "org", "co", "in", "io")]
                    if parts:
                        nice = parts[0].capitalize()
                        self.v_name.set(nice)
                        if not self._pkg_edited:
                            slug = re.sub(r"[^a-zA-Z0-9]", "", nice).lower()
                            if slug:
                                self.v_pkg.set(f"com.webtoapp.{slug}")
            except Exception:
                pass
        self._draw_simulator()

    def _on_name_change(self, *_):
        if not self._pkg_edited:
            slug = re.sub(r"[^a-zA-Z0-9]", "", self.v_name.get().strip()).lower()
            if slug:
                self.v_pkg.set(f"com.webtoapp.{slug}")
        self._draw_simulator()

    def _on_color_change(self, *_):
        c = self.v_color.get().strip()
        if re.match(r"^#[0-9A-Fa-f]{6}$", c):
            try:
                self._swatch.config(bg=c)
            except Exception:
                pass
        self._draw_simulator()

    def _draw_simulator(self):
        cv = self._sim_canvas
        cv.delete("all")

        theme = self.v_color.get().strip()
        if not re.match(r"^#[0-9A-Fa-f]{6}$", theme):
            theme = ACCENT

        name = self.v_name.get().strip() or "My App"
        url = self.v_url.get().strip() or "https://example.com"
        if len(url) > 30:
            url_disp = url[:28] + "…"
        else:
            url_disp = url

        # Outer phone bezel
        cv.create_rectangle(18, 8, 232, 420, fill="#0B0B0E", outline="#3A3A48", width=3)
        # Screen area
        cv.create_rectangle(26, 20, 224, 408, fill="#FFFFFF", outline="")
        # Status bar (tinted with theme color)
        cv.create_rectangle(26, 20, 224, 44, fill=theme, outline="")
        cv.create_text(44, 32, text="9:41", fill="#FFFFFF", font=("Segoe UI", 8, "bold"), anchor="w")
        # Speaker notch
        cv.create_rectangle(96, 22, 154, 30, fill="#0B0B0E", outline="")

        # App Header Bar
        cv.create_rectangle(26, 44, 224, 82, fill=theme, outline="")
        cv.create_text(40, 63, text=name[:18], fill="#FFFFFF", font=("Segoe UI", 11, "bold"), anchor="w")

        # Simulated WebView Content
        cv.create_rectangle(36, 96, 214, 158, fill="#F3F4F6", outline="#E5E7EB")
        if self._sim_icon_tk:
            cv.create_image(60, 127, image=self._sim_icon_tk)
        else:
            cv.create_oval(44, 111, 76, 143, fill=theme, outline="")
            cv.create_text(60, 127, text=name[0].upper(), fill="#FFFFFF", font=("Segoe UI", 12, "bold"))

        cv.create_text(86, 118, text=name[:14], fill="#111827", font=("Segoe UI", 9, "bold"), anchor="w")
        cv.create_text(86, 136, text=url_disp, fill="#6B7280", font=("Segoe UI", 7), anchor="w")

        # Capability Pills inside preview
        pills = [
            ("📱  Responsive Phone & Tablet", True),
            ("📷  Camera & QR Ready", self.v_camera.get()),
            ("🔄  Pull-to-Refresh", self.v_pull.get()),
            ("↩️  Hardware Back Nav", self.v_back.get()),
            ("🔓  HTTP Cleartext" if self.v_clear.get() else "🔒  HTTPS Secure", True),
        ]
        y = 176
        for text, active in pills:
            bg_p = "#EFF6FF" if active else "#F9FAFB"
            fg_p = "#1D4ED8" if active else "#9CA3AF"
            cv.create_rectangle(36, y, 214, y + 26, fill=bg_p, outline="#E5E7EB")
            cv.create_text(46, y + 13, text=text, fill=fg_p, font=("Segoe UI", 8), anchor="w")
            y += 32

        # Bottom home indicator
        cv.create_rectangle(90, 398, 160, 402, fill="#D1D5DB", outline="")

    # ── event handlers ────────────────────────────────────────

    def _browse_icon(self):
        p = filedialog.askopenfilename(
            title="Select App Icon (PNG)",
            filetypes=[("PNG images", "*.png"), ("All files", "*.*")],
        )
        if not p:
            return
        ok, msg = validate_icon(p)
        if not ok:
            messagebox.showwarning("Invalid Icon", msg)
            return
        self.v_icon.set(p)
        self._icon_status.config(text=msg, fg=SUCCESS)
        if _HAS_PIL:
            try:
                img = Image.open(p)
                thumb = img.copy()
                thumb.thumbnail((40, 40), Image.LANCZOS)
                self._icon_tk = ImageTk.PhotoImage(thumb)
                self._icon_preview.config(image=self._icon_tk, text="", width=44, height=44)

                sim = img.copy()
                sim.thumbnail((32, 32), Image.LANCZOS)
                self._sim_icon_tk = ImageTk.PhotoImage(sim)
                self._draw_simulator()
            except Exception:
                pass

    def _clear_icon(self):
        self.v_icon.set("")
        self._icon_tk = None
        self._sim_icon_tk = None
        self._icon_preview.config(image="", text="📱", width=4, height=2)
        self._icon_status.config(text="Optional — 1024×1024 PNG recommended", fg=TEXT_SEC)
        self._draw_simulator()

    def _pick_color(self):
        try:
            _, hx = colorchooser.askcolor(color=self.v_color.get(), title="Theme Color")
            if hx:
                self.v_color.set(hx.upper())
        except Exception:
            pass

    def _browse_out(self):
        p = filedialog.askdirectory(title="Select Output Folder")
        if p:
            self.v_outdir.set(p)

    def _open_output(self):
        p = self.v_outdir.get().strip()
        if p and os.path.isdir(p):
            webbrowser.open(p)
        else:
            messagebox.showinfo("Output Folder", "Output folder does not exist yet. Build an app first.")

    def _save_apk(self):
        if not self._last_apk or not os.path.isfile(self._last_apk):
            messagebox.showinfo("No APK", "Build the app first to generate an APK.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save APK As",
            defaultextension=".apk",
            filetypes=[("Android APK", "*.apk")],
            initialfile=os.path.basename(self._last_apk),
        )
        if dest:
            shutil.copy2(self._last_apk, dest)
            messagebox.showinfo("Saved", f"APK saved to:\n{dest}")

    # ── validation & build ────────────────────────────────────

    def _validate(self):
        url = self.v_url.get().strip()
        if not re.match(r"^https?://.+", url):
            return False, "Please enter a valid Website URL starting with http:// or https://"
        name = self.v_name.get().strip()
        if not name:
            return False, "App Name is required."
        pkg = self.v_pkg.get().strip()
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*){1,}$", pkg):
            return False, "Package ID must be reverse-DNS (e.g. com.company.myapp)."
        color = self.v_color.get().strip()
        if not re.match(r"^#[0-9A-Fa-f]{6}$", color):
            return False, "Theme Color must be a 6-digit hex code (e.g. #4299ED)."
        if not self.v_outdir.get().strip():
            return False, "Output Folder is required."
        icon = self.v_icon.get().strip()
        if icon:
            ok, msg = validate_icon(icon)
            if not ok:
                return False, f"Icon error: {msg}"
        return True, ""

    def _enqueue(self, msg):
        self._log_q.put(msg)

    def _poll_log(self):
        while True:
            try:
                msg = self._log_q.get_nowait()
            except queue.Empty:
                break
            self._log.config(state="normal")
            tag = None
            if "✅" in msg or "✓" in msg:
                tag = "ok"
            elif "❌" in msg or "FAIL" in msg.upper() or msg.startswith("Error"):
                tag = "err"
            elif "⚠" in msg:
                tag = "warn"
            elif msg.startswith("$"):
                tag = "cmd"
            elif msg.startswith("━") or msg.lstrip().startswith("Step "):
                tag = "info"
            self._log.insert("end", msg + "\n", tag or ())
            self._log.see("end")
            self._log.config(state="disabled")
        self.root.after(100, self._poll_log)

    def _on_build(self):
        ok, err = self._validate()
        if not ok:
            messagebox.showerror("Check Inputs", err)
            return

        config = {
            "app_name":        self.v_name.get().strip(),
            "package_id":      self.v_pkg.get().strip(),
            "website_url":     self.v_url.get().strip(),
            "icon_path":       self.v_icon.get().strip(),
            "theme_color":     self.v_color.get().strip(),
            "android":         True,
            "ios":             self.v_ios.get(),
            "orientation":     self.v_orient.get(),
            "cleartext":       self.v_clear.get(),
            "camera":          self.v_camera.get(),
            "pull_to_refresh": self.v_pull.get(),
            "back_navigation": self.v_back.get(),
            "output_dir":      self.v_outdir.get().strip(),
        }
        os.makedirs(config["output_dir"], exist_ok=True)

        self._switch_tab("console")
        self._log.config(state="normal")
        self._log.delete("1.0", "end")
        self._log.config(state="disabled")
        self.v_progress.set(0)

        self._pill_status.config(text="● Building…", fg=WARN)
        self._status_lbl.config(text="Building APK… (first run auto-installs missing SDKs)", fg=ACCENT)
        self._btn_build.config(state="disabled", text="Building…")
        self._btn_cancel.config(state="normal")
        self._btn_save.config(state="disabled", bg=BG_INPUT, fg=TEXT_SEC)
        self._last_apk = None

        self.builder = AppBuilder(
            config,
            log_callback=self._enqueue,
            progress_callback=lambda p: self.root.after(0, self.v_progress.set, p),
        )
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self):
        try:
            ok = self.builder.build()
        except Exception as exc:
            self._enqueue(f"\n❌ Unexpected error: {exc}")
            import traceback as tb
            self._enqueue(tb.format_exc())
            ok = False
        self.root.after(0, self._done, ok)

    def _done(self, success):
        self._btn_build.config(state="normal", text="🔨  Build & Download APK")
        self._btn_cancel.config(state="disabled")
        if success:
            self.v_progress.set(1.0)
            self._pill_status.config(text="● Built", fg=SUCCESS)
            self._status_lbl.config(text="✅ APK built successfully!", fg=SUCCESS)
            if self.builder and self.builder.apk_path and os.path.isfile(self.builder.apk_path):
                self._last_apk = self.builder.apk_path
                self._btn_save.config(state="normal", bg=SUCCESS, fg="#FFFFFF")
            messagebox.showinfo(
                "APK Ready",
                "Your Android APK has been built successfully!\n\n"
                "Click 'Save APK As …' to download it anywhere.",
            )
        else:
            self._pill_status.config(text="● Failed", fg=ERR)
            self._status_lbl.config(text="❌ Build failed — check the log below.", fg=ERR)

    def _on_cancel(self):
        if self.builder:
            self.builder.cancel()
            self._status_lbl.config(text="Cancelling build…", fg=WARN)

    # ── dialogs ───────────────────────────────────────────────

    def _dlg_deps(self):
        deps = check_dependencies()
        lines = ["Environment Check\n"]
        for name, info in deps.items():
            icon = "✅" if info["installed"] else "❌"
            ver = info.get("version", "")
            lines.append(f"{icon}  {name}:  {ver or 'NOT FOUND'}")
        lines.append("")
        if all(v["installed"] for v in deps.values()):
            lines.append("✅  All prerequisites are installed and ready.")
        else:
            lines.append("💡  Missing tools are installed automatically when you click Build.")

        win = tk.Toplevel(self.root)
        win.title("SDK & Environment Check")
        win.geometry("540x300")
        win.configure(bg=BG_CARD)
        win.transient(self.root)
        win.grab_set()
        t = tk.Text(win, font=("Consolas", 10), wrap="word",
                    bg=BG_INPUT, fg=TEXT_PRI, relief="flat", padx=16, pady=16)
        t.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        t.insert("1.0", "\n".join(lines))
        t.config(state="disabled")
        self._btn_flat(win, "Close", win.destroy, accent=True).pack(pady=(0, 12))


# ──────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()
    WebToAppStudio(root)
    root.mainloop()


if __name__ == "__main__":
    main()
