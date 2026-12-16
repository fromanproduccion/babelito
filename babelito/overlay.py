"""Overlay flotante estilo YouTube para mostrar subtítulos en español sobre VLC."""

from __future__ import annotations

import logging
import sys
import tkinter as tk
from typing import Callable, Optional

from babelito.engine import BabelitoEngine

logger = logging.getLogger(__name__)

# Color clave para transparencia real en Windows
TRANSPARENT_KEY = "#010101"
PILL_BG = "#111111"
BAR_BG = "#1E1E1E"
TEXT_PRIMARY = "#FFFFFF"
TEXT_SECONDARY = "#D0D0D0"
ACCENT = "#4EA8DE"


class SubtitleOverlay:
    """Ventana flotante sin bordes estilo YouTube con controles compactos."""

    def __init__(
        self,
        engine: BabelitoEngine,
        font_size: int = 24,
        bilingual: bool = False,
        on_close: Optional[Callable[[], None]] = None,
    ) -> None:
        self.engine = engine
        self.font_size = max(14, min(48, font_size))
        self.bilingual = bilingual
        self.on_close = on_close

        self._drag_x = 0
        self._drag_y = 0
        self._controls_visible = True
        self._root: Optional[tk.Tk] = None

    def run(self) -> None:
        """Inicia el bucle principal de tkinter (bloqueante en el hilo principal)."""
        root = tk.Tk()
        self._root = root
        root.title("Babelito — Subtítulos en tiempo real")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.90)

        if sys.platform == "win32":
            root.configure(bg=TRANSPARENT_KEY)
            root.attributes("-transparentcolor", TRANSPARENT_KEY)
        else:
            root.configure(bg=PILL_BG)

        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        win_w = min(1040, int(screen_w * 0.80))
        win_h = 170
        pos_x = (screen_w - win_w) // 2
        pos_y = screen_h - win_h - 85
        root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")

        # Contenedor principal
        bg_outer = TRANSPARENT_KEY if sys.platform == "win32" else PILL_BG
        container = tk.Frame(root, bg=bg_outer)
        container.pack(fill=tk.BOTH, expand=True)

        # Barra compacta de controles (arrastrar, tamaño, sincronización, bilingüe, cerrar)
        self._bar = tk.Frame(container, bg=BAR_BG, padx=8, pady=3)
        self._bar.pack(side=tk.TOP, anchor="center", pady=(0, 6))

        drag_lbl = tk.Label(
            self._bar,
            text="⠿ Babelito",
            bg=BAR_BG,
            fg=ACCENT,
            font=("Segoe UI", 9, "bold"),
            cursor="fleur",
            padx=4,
        )
        drag_lbl.pack(side=tk.LEFT)
        drag_lbl.bind("<ButtonPress-1>", self._start_drag)
        drag_lbl.bind("<B1-Motion>", self._on_drag)

        self._status_lbl = tk.Label(
            self._bar,
            text="Esperando VLC...",
            bg=BAR_BG,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 9),
            padx=8,
        )
        self._status_lbl.pack(side=tk.LEFT)
        self._status_lbl.bind("<ButtonPress-1>", self._start_drag)
        self._status_lbl.bind("<B1-Motion>", self._on_drag)

        btn_cfg = {
            "bg": "#2B2B2B",
            "fg": TEXT_PRIMARY,
            "activebackground": "#3F3F3F",
            "activeforeground": TEXT_PRIMARY,
            "relief": tk.FLAT,
            "font": ("Segoe UI", 8, "bold"),
            "padx": 6,
            "pady": 1,
            "cursor": "hand2",
        }

        tk.Button(self._bar, text="-1s", command=lambda: self.engine.nudge_time(-1.0), **btn_cfg).pack(
            side=tk.LEFT, padx=2
        )
        tk.Button(self._bar, text="+1s", command=lambda: self.engine.nudge_time(1.0), **btn_cfg).pack(
            side=tk.LEFT, padx=2
        )
        tk.Button(self._bar, text="A-", command=lambda: self._change_font(-2), **btn_cfg).pack(
            side=tk.LEFT, padx=2
        )
        tk.Button(self._bar, text="A+", command=lambda: self._change_font(2), **btn_cfg).pack(
            side=tk.LEFT, padx=2
        )

        self._bi_btn = tk.Button(
            self._bar,
            text="ES+Orig" if self.bilingual else "Solo ES",
            command=self._toggle_bilingual,
            **btn_cfg,
        )
        self._bi_btn.pack(side=tk.LEFT, padx=2)

        tk.Button(self._bar, text="✕", command=self._handle_close, **btn_cfg).pack(
            side=tk.LEFT, padx=(6, 0)
        )

        # Pastilla estilo YouTube para el texto del subtítulo
        self._pill = tk.Frame(container, bg=PILL_BG, padx=18, pady=10)
        self._pill.pack(side=tk.TOP, anchor="center")

        self._sub_es_lbl = tk.Label(
            self._pill,
            text="Abrí un video en VLC → Ver → Babelito → Iniciar",
            bg=PILL_BG,
            fg=TEXT_PRIMARY,
            font=("Segoe UI", self.font_size, "bold"),
            wraplength=win_w - 60,
            justify=tk.CENTER,
        )
        self._sub_es_lbl.pack(side=tk.TOP)

        self._sub_orig_lbl = tk.Label(
            self._pill,
            text="",
            bg=PILL_BG,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", max(12, self.font_size - 7)),
            wraplength=win_w - 60,
            justify=tk.CENTER,
        )
        if self.bilingual:
            self._sub_orig_lbl.pack(side=tk.TOP, pady=(4, 0))

        # Permitir arrastrar también desde el texto del subtítulo
        for widget in (self._pill, self._sub_es_lbl, self._sub_orig_lbl):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        root.protocol("WM_DELETE_WINDOW", self._handle_close)
        root.after(120, self._poll_engine)
        root.mainloop()

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x_root - self._root.winfo_x()
        self._drag_y = event.y_root - self._root.winfo_y()

    def _on_drag(self, event: tk.Event) -> None:
        if self._root is None:
            return
        new_x = event.x_root - self._drag_x
        new_y = event.y_root - self._drag_y
        self._root.geometry(f"+{new_x}+{new_y}")

    def _change_font(self, delta: int) -> None:
        self.font_size = max(14, min(48, self.font_size + delta))
        self._sub_es_lbl.config(font=("Segoe UI", self.font_size, "bold"))
        self._sub_orig_lbl.config(font=("Segoe UI", max(12, self.font_size - 7)))

    def _toggle_bilingual(self) -> None:
        self.bilingual = not self.bilingual
        self.engine.config.bilingual = self.bilingual
        self._bi_btn.config(text="ES+Orig" if self.bilingual else "Solo ES")
        if self.bilingual:
            self._sub_orig_lbl.pack(side=tk.TOP, pady=(4, 0))
        else:
            self._sub_orig_lbl.pack_forget()

    def _poll_engine(self) -> None:
        if self._root is None:
            return
        status = self.engine.get_status()
        self._status_lbl.config(text=status.status_message[:65])

        if status.current_subtitle_es:
            self._sub_es_lbl.config(text=status.current_subtitle_es, fg=TEXT_PRIMARY)
            if not self._pill.winfo_ismapped():
                self._pill.pack(side=tk.TOP, anchor="center")
        elif status.running:
            # Mientras corre pero nadie habla, ocultar pastilla si ya tenemos subtítulos previos
            if status.cues_count > 0:
                self._sub_es_lbl.config(text="")
                if self._pill.winfo_ismapped():
                    self._pill.pack_forget()
            else:
                self._sub_es_lbl.config(
                    text=status.status_message,
                    fg=TEXT_SECONDARY,
                )
                if not self._pill.winfo_ismapped():
                    self._pill.pack(side=tk.TOP, anchor="center")
        else:
            self._sub_es_lbl.config(
                text="Abrí un video en VLC → Ver → Babelito → Iniciar",
                fg=TEXT_SECONDARY,
            )
            if not self._pill.winfo_ismapped():
                self._pill.pack(side=tk.TOP, anchor="center")

        if self.bilingual:
            orig = status.current_subtitle_original
            if orig and orig.strip() != status.current_subtitle_es.strip():
                self._sub_orig_lbl.config(text=orig)
            else:
                self._sub_orig_lbl.config(text="")

        self._root.after(120, self._poll_engine)

    def _handle_close(self) -> None:
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass
        if self._root is not None:
            self._root.destroy()
            self._root = None
