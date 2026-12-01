"""Диалоговые окна добавления узла и сводного опроса группы компьютеров."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from logic.remote_client import HostValidator, RemoteClient


class HostDialog(tk.Toplevel):
    """Модальное окно добавления или редактирования параметров удалённого узла."""

    def __init__(
        self,
        parent: tk.Misc,
        client: RemoteClient,
        initial: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(parent)
        self.client = client
        self.result: dict[str, Any] | None = None

        self.title("Параметры удалённого узла" if initial else "Добавление нового узла")
        self.configure(bg="#F8FAFC")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.var_name = tk.StringVar(value=initial.get("name", "") if initial else "")
        self.var_addr = tk.StringVar(value=initial.get("address", "") if initial else "")
        self.var_port = tk.StringVar(
            value=str(initial.get("port", 8765)) if initial else "8765"
        )
        self.var_token = tk.StringVar(value=initial.get("token", "") if initial else "")
        self.var_status = tk.StringVar(value="")

        self._build_ui()
        self._center_window(520, 360)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._on_save())

    def _center_window(self, min_width: int, min_height: int) -> None:
        self.update_idletasks()
        width = max(min_width, self.winfo_reqwidth() + 20)
        height = max(min_height, self.winfo_reqheight() + 20)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self) -> None:
        container = tk.Frame(self, bg="#F8FAFC", padx=22, pady=18)
        container.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            container,
            text="Настройка подключения к агенту",
            font=("Segoe UI", 13, "bold"),
            bg="#F8FAFC",
            fg="#0F172A",
        ).pack(anchor="w", pady=(0, 14))

        form = tk.Frame(container, bg="#F8FAFC")
        form.pack(fill=tk.X)
        form.columnconfigure(1, weight=1)

        fields = [
            ("Название узла:", self.var_name),
            ("IP-адрес / хост:", self.var_addr),
            ("TCP-порт агента:", self.var_port),
            ("Токен доступа:", self.var_token),
        ]
        for row_idx, (label_text, var) in enumerate(fields):
            tk.Label(
                form,
                text=label_text,
                font=("Segoe UI", 10),
                bg="#F8FAFC",
                fg="#334155",
            ).grid(row=row_idx, column=0, sticky="w", pady=6, padx=(0, 12))
            entry = ttk.Entry(form, textvariable=var, font=("Segoe UI", 10))
            entry.grid(row=row_idx, column=1, sticky="ew", pady=6)
            if row_idx == 0:
                entry.focus_set()

        self.lbl_status = tk.Label(
            container,
            textvariable=self.var_status,
            font=("Segoe UI", 9),
            bg="#F8FAFC",
            fg="#475569",
            wraplength=410,
            justify="left",
        )
        self.lbl_status.pack(anchor="w", pady=(10, 10))

        btn_bar = tk.Frame(container, bg="#F8FAFC")
        btn_bar.pack(fill=tk.X, side=tk.BOTTOM)

        ttk.Button(
            btn_bar,
            text="Проверить связь",
            command=self._on_test_connection,
        ).pack(side=tk.LEFT)

        ttk.Button(
            btn_bar,
            text="Отмена",
            command=self.destroy,
        ).pack(side=tk.RIGHT, padx=(8, 0))

        ttk.Button(
            btn_bar,
            text="Сохранить",
            style="Primary.TButton",
            command=self._on_save,
        ).pack(side=tk.RIGHT)

    def _on_test_connection(self) -> None:
        ok, err = HostValidator.validate_host_entry(
            self.var_name.get() or "Тест",
            self.var_addr.get(),
            self.var_port.get(),
        )
        if not ok:
            self.lbl_status.configure(fg="#DC2626")
            self.var_status.set(err)
            return

        self.lbl_status.configure(fg="#475569")
        self.var_status.set("Проверка соединения с узлом...")
        self.update_idletasks()

        reachable, message = self.client.check_health(
            address=self.var_addr.get().strip(),
            port=int(self.var_port.get().strip()),
            token=self.var_token.get().strip(),
            timeout=2.5,
        )
        if reachable:
            self.lbl_status.configure(fg="#15803D")
            self.var_status.set(f"Успешно: {message}")
        else:
            self.lbl_status.configure(fg="#DC2626")
            self.var_status.set(message)

    def _on_save(self) -> None:
        ok, err = HostValidator.validate_host_entry(
            self.var_name.get(),
            self.var_addr.get(),
            self.var_port.get(),
        )
        if not ok:
            messagebox.showwarning("Проверка параметров", err, parent=self)
            return

        self.result = {
            "name": self.var_name.get().strip(),
            "address": self.var_addr.get().strip(),
            "port": int(self.var_port.get().strip()),
            "token": self.var_token.get().strip(),
        }
        self.destroy()


class SummaryPollDialog(tk.Toplevel):
    """Окно результатов пакетного опроса всех зарегистрированных узлов."""

    def __init__(self, parent: tk.Misc, poll_results: list[dict[str, Any]]) -> None:
        super().__init__(parent)
        self.title("Сводный опрос всех удалённых узлов")
        self.configure(bg="#F8FAFC")
        self.transient(parent)
        self.grab_set()

        self._build_ui(poll_results)
        self._center_window(960, 440)
        self.bind("<Escape>", lambda _e: self.destroy())

    def _center_window(self, min_width: int, min_height: int) -> None:
        self.update_idletasks()
        width = max(min_width, self.winfo_reqwidth() + 24)
        height = max(min_height, self.winfo_reqheight() + 24)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self, poll_results: list[dict[str, Any]]) -> None:
        wrap = tk.Frame(self, bg="#F8FAFC", padx=20, pady=16)
        wrap.pack(fill=tk.BOTH, expand=True)

        online_cnt = sum(1 for item in poll_results if item.get("online"))
        tk.Label(
            wrap,
            text=f"Результаты группового опроса: доступно {online_cnt} из {len(poll_results)} узлов",
            font=("Segoe UI", 12, "bold"),
            bg="#F8FAFC",
            fg="#0F172A",
        ).pack(anchor="w", pady=(0, 12))

        cols = ("name", "endpoint", "status", "os", "cpu", "ram", "uptime")
        tree = ttk.Treeview(wrap, columns=cols, show="headings", height=11)
        headings = {
            "name": ("Узел", 150),
            "endpoint": ("Адрес", 135),
            "status": ("Статус", 105),
            "os": ("ОС", 145),
            "cpu": ("ЦП, %", 75),
            "ram": ("ОЗУ, %", 80),
            "uptime": ("Время работы", 130),
        }
        for cid, (title, width) in headings.items():
            tree.heading(cid, text=title)
            tree.column(cid, width=width, anchor="center" if cid in ("status", "cpu", "ram") else "w")

        for item in poll_results:
            host = item["host"]
            endpoint = f"{host['address']}:{host['port']}"
            if item["online"] and item["snapshot"]:
                snap = item["snapshot"]
                tree.insert(
                    "",
                    tk.END,
                    values=(
                        host["name"],
                        endpoint,
                        "В сети",
                        snap["os"]["os_name"],
                        f"{snap['cpu']['usage_percent']}%",
                        f"{snap['memory']['ram_percent']}%",
                        snap["os"]["uptime_human"],
                    ),
                )
            else:
                tree.insert(
                    "",
                    tk.END,
                    values=(host["name"], endpoint, "Недоступен", item["error"][:45], "-", "-", "-"),
                )

        tree.pack(fill=tk.BOTH, expand=True)

        ttk.Button(
            wrap,
            text="Закрыть",
            command=self.destroy,
        ).pack(anchor="e", pady=(12, 0))
