"""Точка входа клиентского приложения RemoteSysCollector."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from ui.main_window import MainWindow


def enable_dpi_awareness() -> None:
    """Включает чёткую отрисовку шрифтов на экранах с масштабированием Windows."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
