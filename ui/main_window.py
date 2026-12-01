"""Главное окно приложения автоматизированного сбора системной информации."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from data.exporter import ReportExporter
from data.storage import HostStorage
from logic.agent_server import AgentService
from logic.remote_client import RemoteClient
from ui.host_dialog import HostDialog, SummaryPollDialog


class MainWindow:
    """Главное окно клиентского приложения RemoteSysCollector."""

    def __init__(self, root: tk.Tk, storage_path: str = "hosts.json") -> None:
        self.root = root
        self.storage = HostStorage(storage_path)
        self.client = RemoteClient()
        self.exporter = ReportExporter()
        self.demo_agent: AgentService | None = None

        self.hosts: list[dict[str, Any]] = self.storage.load_hosts()
        self.current_snapshot: dict[str, Any] | None = None
        self.current_host_label: str = ""
        self._auto_job: str | None = None
        self._polling_busy: bool = False

        self.root.title("RemoteSysCollector — Автоматизированный сбор системной информации")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        win_w = min(1580, max(1280, sw - 80))
        win_h = min(920, max(760, sh - 100))
        pos_x = max(10, (sw - win_w) // 2)
        pos_y = max(10, (sh - win_h) // 2 - 15)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(1160, 720)
        self.root.configure(bg="#F1F5F9")

        self._configure_styles()
        self._build_layout()
        self._refresh_hosts_tree(select_index=0)
        self._auto_start_demo_agent()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _auto_start_demo_agent(self) -> None:
        """Автоматически поднимает локальный демо-агент при наличии свободного порта 8765."""
        try:
            self.demo_agent = AgentService(
                host="127.0.0.1", port=8765, token="demo-token"
            )
            port = self.demo_agent.start_background()
            self.lbl_agent_state.configure(
                text=f"Демо-агент: активен (127.0.0.1:{port})", fg="#4ADE80"
            )
            self.btn_demo_agent.configure(text="Остановить агент")
        except OSError:
            self.demo_agent = None

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure("TFrame", background="#F1F5F9")
        style.configure("Card.TFrame", background="#FFFFFF")
        style.configure(
            "TButton",
            font=("Segoe UI", 9),
            padding=(10, 6),
            background="#E2E8F0",
            foreground="#0F172A",
        )
        style.map("TButton", background=[("active", "#CBD5E1")])

        style.configure(
            "Primary.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 8),
            background="#2563EB",
            foreground="#FFFFFF",
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#1D4ED8"), ("pressed", "#1E40AF")],
        )

        style.configure(
            "Accent.TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 6),
            background="#0F766E",
            foreground="#FFFFFF",
        )
        style.map("Accent.TButton", background=[("active", "#115E59")])

        style.configure(
            "Treeview",
            font=("Segoe UI", 9),
            rowheight=26,
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground="#0F172A",
        )
        style.configure(
            "Treeview.Heading",
            font=("Segoe UI", 9, "bold"),
            background="#E2E8F0",
            foreground="#1E293B",
            padding=(6, 5),
        )
        style.map(
            "Treeview",
            background=[("selected", "#DBEAFE")],
            foreground=[("selected", "#1E3A8A")],
        )

        style.configure("TNotebook", background="#F1F5F9", borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            font=("Segoe UI", 9, "bold"),
            padding=(12, 6),
            background="#E2E8F0",
            foreground="#334155",
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#FFFFFF")],
            foreground=[("selected", "#1D4ED8")],
        )

        style.configure(
            "Metric.Horizontal.TProgressbar",
            troughcolor="#E2E8F0",
            background="#2563EB",
            thickness=10,
        )

    def _build_layout(self) -> None:
        # Верхняя шапка
        header = tk.Frame(self.root, bg="#1E293B", height=58, padx=20, pady=10)
        header.pack(fill=tk.X, side=tk.TOP)

        title_box = tk.Frame(header, bg="#1E293B")
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text="RemoteSysCollector",
            font=("Segoe UI", 15, "bold"),
            bg="#1E293B",
            fg="#FFFFFF",
        ).pack(side=tk.LEFT)
        tk.Label(
            title_box,
            text="  |  Мониторинг и инвентаризация удалённых компьютеров",
            font=("Segoe UI", 10),
            bg="#1E293B",
            fg="#94A3B8",
        ).pack(side=tk.LEFT, pady=(3, 0))

        agent_box = tk.Frame(header, bg="#1E293B")
        agent_box.pack(side=tk.RIGHT)
        self.lbl_agent_state = tk.Label(
            agent_box,
            text="Локальный демо-агент: остановлен",
            font=("Segoe UI", 9, "bold"),
            bg="#1E293B",
            fg="#FBBF24",
            padx=10,
        )
        self.lbl_agent_state.pack(side=tk.LEFT)
        self.btn_demo_agent = ttk.Button(
            agent_box,
            text="Запустить демо-агент (8765)",
            style="Accent.TButton",
            command=self.toggle_demo_agent,
        )
        self.btn_demo_agent.pack(side=tk.LEFT)

        # Строка состояния внизу
        status_bar = tk.Frame(self.root, bg="#E2E8F0", height=28, padx=16, pady=4)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        self.var_statusbar = tk.StringVar(
            value="Готово к работе. Выберите удалённый узел и нажмите «Собрать данные с узла»."
        )
        tk.Label(
            status_bar,
            textvariable=self.var_statusbar,
            font=("Segoe UI", 9),
            bg="#E2E8F0",
            fg="#334155",
        ).pack(side=tk.LEFT)

        # Основной контейнер
        body = tk.Frame(self.root, bg="#F1F5F9", padx=16, pady=14)
        body.pack(fill=tk.BOTH, expand=True)

        # Левая колонка — управление узлами
        left = tk.Frame(
            body,
            bg="#FFFFFF",
            padx=14,
            pady=12,
            highlightbackground="#CBD5E1",
            highlightthickness=1,
        )
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 14))

        tk.Label(
            left,
            text="Удалённые узлы",
            font=("Segoe UI", 11, "bold"),
            bg="#FFFFFF",
            fg="#0F172A",
        ).pack(anchor="w", pady=(0, 6))

        tree_frame = tk.Frame(left, bg="#FFFFFF")
        tree_frame.pack(fill=tk.X)
        self.hosts_tree = ttk.Treeview(
            tree_frame,
            columns=("name", "addr"),
            show="headings",
            height=6,
            selectmode="browse",
        )
        self.hosts_tree.heading("name", text="Название")
        self.hosts_tree.heading("addr", text="Адрес:Порт")
        self.hosts_tree.column("name", width=165, anchor="w")
        self.hosts_tree.column("addr", width=145, anchor="w")
        self.hosts_tree.pack(fill=tk.X)

        crud_row = tk.Frame(left, bg="#FFFFFF")
        crud_row.pack(fill=tk.X, pady=(8, 14))
        ttk.Button(crud_row, text="+ Добавить", command=self.add_host_dialog).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4)
        )
        ttk.Button(crud_row, text="Изменить", command=self.edit_host_dialog).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=2
        )
        ttk.Button(crud_row, text="Удалить", command=self.delete_selected_host).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0)
        )

        ttk.Separator(left, orient="horizontal").pack(fill=tk.X, pady=6)

        tk.Label(
            left,
            text="Опрос и автоматизация",
            font=("Segoe UI", 11, "bold"),
            bg="#FFFFFF",
            fg="#0F172A",
        ).pack(anchor="w", pady=(4, 8))

        self.btn_collect = ttk.Button(
            left,
            text="Собрать данные с узла",
            style="Primary.TButton",
            command=self.collect_selected_host,
        )
        self.btn_collect.pack(fill=tk.X, pady=(0, 6))

        ttk.Button(
            left,
            text="Сводный опрос всех узлов",
            command=self.poll_all_hosts_dialog,
        ).pack(fill=tk.X, pady=(0, 10))

        auto_row = tk.Frame(left, bg="#FFFFFF")
        auto_row.pack(fill=tk.X, pady=(0, 10))
        self.var_auto = tk.BooleanVar(value=False)
        self.var_interval = tk.IntVar(value=10)
        tk.Checkbutton(
            auto_row,
            text="Автоопрос каждые (сек.):",
            variable=self.var_auto,
            command=self._toggle_auto_poll,
            bg="#FFFFFF",
            fg="#1E293B",
            activebackground="#FFFFFF",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT)
        tk.Spinbox(
            auto_row,
            from_=5,
            to=300,
            increment=5,
            textvariable=self.var_interval,
            width=5,
            font=("Segoe UI", 9),
        ).pack(side=tk.RIGHT)

        ttk.Separator(left, orient="horizontal").pack(fill=tk.X, pady=8)

        tk.Label(
            left,
            text="Экспорт отчёта",
            font=("Segoe UI", 11, "bold"),
            bg="#FFFFFF",
            fg="#0F172A",
        ).pack(anchor="w", pady=(4, 8))

        exp_row = tk.Frame(left, bg="#FFFFFF")
        exp_row.pack(fill=tk.X)
        ttk.Button(
            exp_row, text="JSON", command=lambda: self.export_current_report("json")
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        ttk.Button(
            exp_row, text="CSV", command=lambda: self.export_current_report("csv")
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(
            exp_row, text="HTML", command=lambda: self.export_current_report("html")
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))

        # Правая рабочая область
        right = tk.Frame(body, bg="#F1F5F9")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Карточки ключевых метрик
        cards_row = tk.Frame(right, bg="#F1F5F9")
        cards_row.pack(fill=tk.X, pady=(0, 12))
        for col_idx in range(4):
            cards_row.columnconfigure(col_idx, weight=1, uniform="cards")

        self.var_card_os_main = tk.StringVar(value="Нет данных")
        self.var_card_os_sub = tk.StringVar(value="Ожидание опроса узла")
        self._make_card(
            cards_row, 0, "Узел и система", self.var_card_os_main, self.var_card_os_sub
        )

        self.var_card_cpu_main = tk.StringVar(value="0.0 %")
        self.var_card_cpu_sub = tk.StringVar(value="Ядра: - | Частота: -")
        self.pb_cpu = self._make_card(
            cards_row,
            1,
            "Загрузка процессора",
            self.var_card_cpu_main,
            self.var_card_cpu_sub,
            with_bar=True,
        )

        self.var_card_ram_main = tk.StringVar(value="0.0 / 0.0 ГБ")
        self.var_card_ram_sub = tk.StringVar(value="Использование ОЗУ: 0%")
        self.pb_ram = self._make_card(
            cards_row,
            2,
            "Оперативная память",
            self.var_card_ram_main,
            self.var_card_ram_sub,
            with_bar=True,
        )

        self.var_card_net_main = tk.StringVar(value="0.0 / 0.0 МБ")
        self.var_card_net_sub = tk.StringVar(value="Снимок: -")
        self._make_card(
            cards_row,
            3,
            "Трафик (Отпр. / Прин.)",
            self.var_card_net_main,
            self.var_card_net_sub,
            last=True,
        )

        # Вкладки детальной информации
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._build_overview_tab()
        self._build_disks_tab()
        self._build_network_tab()
        self._build_processes_tab()

    def _make_card(
        self,
        parent: tk.Frame,
        col: int,
        title: str,
        main_var: tk.StringVar,
        sub_var: tk.StringVar,
        with_bar: bool = False,
        last: bool = False,
    ) -> ttk.Progressbar | None:
        card = tk.Frame(
            parent,
            bg="#FFFFFF",
            padx=14,
            pady=12,
            highlightbackground="#CBD5E1",
            highlightthickness=1,
        )
        card.grid(row=0, column=col, sticky="nsew", padx=(0, 0 if last else 10))
        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 9, "bold"),
            bg="#FFFFFF",
            fg="#64748B",
        ).pack(anchor="w")
        tk.Label(
            card,
            textvariable=main_var,
            font=("Segoe UI", 11, "bold"),
            bg="#FFFFFF",
            fg="#0F172A",
        ).pack(anchor="w", pady=(3, 4))

        bar: ttk.Progressbar | None = None
        if with_bar:
            bar = ttk.Progressbar(
                card,
                style="Metric.Horizontal.TProgressbar",
                orient="horizontal",
                mode="determinate",
                maximum=100,
            )
            bar.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            card,
            textvariable=sub_var,
            font=("Segoe UI", 8),
            bg="#FFFFFF",
            fg="#475569",
            justify="left",
        ).pack(anchor="w")
        return bar

    def _build_overview_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg="#FFFFFF", padx=12, pady=12)
        self.notebook.add(tab, text="Общие сведения и ЦП")

        cols = ("category", "param", "value")
        self.overview_tree = ttk.Treeview(tab, columns=cols, show="headings")
        self.overview_tree.heading("category", text="Подсистема")
        self.overview_tree.heading("param", text="Параметр")
        self.overview_tree.heading("value", text="Значение")
        self.overview_tree.column("category", width=160, anchor="w")
        self.overview_tree.column("param", width=280, anchor="w")
        self.overview_tree.column("value", width=400, anchor="w")

        vsb = ttk.Scrollbar(tab, orient="vertical", command=self.overview_tree.yview)
        self.overview_tree.configure(yscrollcommand=vsb.set)
        self.overview_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_disks_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg="#FFFFFF", padx=12, pady=12)
        self.notebook.add(tab, text="Дисковые разделы")

        cols = ("device", "mount", "fstype", "total", "used", "free", "percent")
        self.disks_tree = ttk.Treeview(tab, columns=cols, show="headings")
        specs = [
            ("device", "Устройство", 120, "w"),
            ("mount", "Точка монтирования", 160, "w"),
            ("fstype", "Файловая система", 130, "center"),
            ("total", "Всего, ГБ", 110, "center"),
            ("used", "Занято, ГБ", 110, "center"),
            ("free", "Свободно, ГБ", 110, "center"),
            ("percent", "Заполнено, %", 115, "center"),
        ]
        for cid, title, w, anc in specs:
            self.disks_tree.heading(cid, text=title)
            self.disks_tree.column(cid, width=w, anchor=anc)
        self.disks_tree.pack(fill=tk.BOTH, expand=True)

    def _build_network_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg="#FFFFFF", padx=12, pady=12)
        self.notebook.add(tab, text="Сетевые интерфейсы")

        cols = ("name", "state", "ipv4", "mac", "speed")
        self.net_tree = ttk.Treeview(tab, columns=cols, show="headings")
        specs = [
            ("name", "Имя интерфейса", 220, "w"),
            ("state", "Состояние", 110, "center"),
            ("ipv4", "IPv4-адрес", 180, "w"),
            ("mac", "MAC-адрес", 180, "w"),
            ("speed", "Скорость, Мбит/с", 140, "center"),
        ]
        for cid, title, w, anc in specs:
            self.net_tree.heading(cid, text=title)
            self.net_tree.column(cid, width=w, anchor=anc)
        self.net_tree.pack(fill=tk.BOTH, expand=True)

    def _build_processes_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg="#FFFFFF", padx=12, pady=12)
        self.notebook.add(tab, text="Активные процессы")

        filter_bar = tk.Frame(tab, bg="#FFFFFF")
        filter_bar.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            filter_bar,
            text="Поиск процесса по имени:",
            font=("Segoe UI", 9, "bold"),
            bg="#FFFFFF",
            fg="#334155",
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.var_proc_filter = tk.StringVar(value="")
        self.var_proc_filter.trace_add("write", lambda *_: self._render_processes_table())
        ttk.Entry(filter_bar, textvariable=self.var_proc_filter, width=32).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(
            filter_bar,
            text="Сбросить",
            command=lambda: self.var_proc_filter.set(""),
        ).pack(side=tk.LEFT)

        cols = ("pid", "name", "user", "cpu", "mem", "status")
        self.proc_tree = ttk.Treeview(tab, columns=cols, show="headings")
        specs = [
            ("pid", "PID", 85, "center"),
            ("name", "Имя процесса", 250, "w"),
            ("user", "Пользователь", 160, "w"),
            ("cpu", "ЦП, %", 95, "center"),
            ("mem", "Память, МБ", 115, "center"),
            ("status", "Статус", 120, "center"),
        ]
        for cid, title, w, anc in specs:
            self.proc_tree.heading(cid, text=title)
            self.proc_tree.column(cid, width=w, anchor=anc)

        vsb = ttk.Scrollbar(tab, orient="vertical", command=self.proc_tree.yview)
        self.proc_tree.configure(yscrollcommand=vsb.set)
        self.proc_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

    def _refresh_hosts_tree(self, select_index: int | None = None) -> None:
        for item in self.hosts_tree.get_children():
            self.hosts_tree.delete(item)
        for idx, host in enumerate(self.hosts):
            self.hosts_tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(host["name"], f"{host['address']}:{host['port']}"),
            )
        if select_index is not None and 0 <= select_index < len(self.hosts):
            self.hosts_tree.selection_set(str(select_index))

    def _get_selected_index(self) -> int | None:
        sel = self.hosts_tree.selection()
        if not sel:
            return None
        return int(sel[0])

    def toggle_demo_agent(self) -> None:
        """Включает или выключает локальный агент для проверки и демонстрации."""
        if self.demo_agent and self.demo_agent.is_running:
            self.demo_agent.stop()
            self.demo_agent = None
            self.lbl_agent_state.configure(
                text="Локальный демо-агент: остановлен", fg="#FBBF24"
            )
            self.btn_demo_agent.configure(text="Запустить демо-агент (8765)")
            self.var_statusbar.set("Локальный демонстрационный агент остановлен.")
            return

        try:
            self.demo_agent = AgentService(
                host="127.0.0.1", port=8765, token="demo-token"
            )
            port = self.demo_agent.start_background()
            self.lbl_agent_state.configure(
                text=f"Демо-агент: активен (127.0.0.1:{port})", fg="#4ADE80"
            )
            self.btn_demo_agent.configure(text="Остановить агент")
            self.var_statusbar.set(
                f"Запущен встроенный агент на 127.0.0.1:{port} (токен: demo-token)."
            )
        except OSError as exc:
            self.demo_agent = None
            messagebox.showerror(
                "Ошибка запуска агента",
                f"Не удалось занять порт 8765:\n{exc}",
                parent=self.root,
            )

    def add_host_dialog(self) -> None:
        dlg = HostDialog(self.root, self.client)
        self.root.wait_window(dlg)
        if dlg.result:
            self.hosts.append(dlg.result)
            self.storage.save_hosts(self.hosts)
            self._refresh_hosts_tree(select_index=len(self.hosts) - 1)
            self.var_statusbar.set(f"Добавлен узел «{dlg.result['name']}».")

    def edit_host_dialog(self) -> None:
        idx = self._get_selected_index()
        if idx is None:
            messagebox.showinfo("Выбор узла", "Выберите узел в списке слева.", parent=self.root)
            return
        dlg = HostDialog(self.root, self.client, initial=self.hosts[idx])
        self.root.wait_window(dlg)
        if dlg.result:
            self.hosts[idx] = dlg.result
            self.storage.save_hosts(self.hosts)
            self._refresh_hosts_tree(select_index=idx)
            self.var_statusbar.set(f"Обновлены параметры узла «{dlg.result['name']}».")

    def delete_selected_host(self) -> None:
        idx = self._get_selected_index()
        if idx is None:
            messagebox.showinfo("Выбор узла", "Выберите узел для удаления.", parent=self.root)
            return
        host_name = self.hosts[idx]["name"]
        if messagebox.askyesno(
            "Подтверждение удаления",
            f"Удалить узел «{host_name}» из списка?",
            parent=self.root,
        ):
            self.hosts.pop(idx)
            self.storage.save_hosts(self.hosts)
            next_sel = min(idx, len(self.hosts) - 1) if self.hosts else None
            self._refresh_hosts_tree(select_index=next_sel)
            self.var_statusbar.set(f"Узел «{host_name}» удалён.")

    def collect_selected_host(self, silent_errors: bool = False) -> None:
        if self._polling_busy:
            return
        idx = self._get_selected_index()
        if idx is None:
            if not silent_errors:
                messagebox.showinfo(
                    "Выбор узла", "Выберите узел в списке для сбора данных.", parent=self.root
                )
            return

        host_cfg = dict(self.hosts[idx])
        self._polling_busy = True
        self.btn_collect.configure(state="disabled")
        self.var_statusbar.set(
            f"Выполняется запрос к {host_cfg['name']} ({host_cfg['address']}:{host_cfg['port']})..."
        )

        def _worker() -> None:
            try:
                snap = self.client.fetch_sysinfo(
                    address=host_cfg["address"],
                    port=int(host_cfg["port"]),
                    token=host_cfg.get("token", ""),
                    timeout=5.0,
                    limit=40,
                )
                self.root.after(0, lambda: self._on_snapshot_received(host_cfg, snap))
            except Exception as exc:
                err_text = str(exc)
                self.root.after(
                    0, lambda: self._on_snapshot_error(host_cfg, err_text, silent_errors)
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_snapshot_received(
        self, host_cfg: dict[str, Any], snapshot: dict[str, Any]
    ) -> None:
        self._polling_busy = False
        self.btn_collect.configure(state="normal")
        self.current_snapshot = snapshot
        self.current_host_label = host_cfg["name"]
        self._update_dashboard(snapshot)
        self.var_statusbar.set(
            f"Данные успешно получены с узла «{host_cfg['name']}» ({snapshot['collected_at']})."
        )

    def _on_snapshot_error(
        self, host_cfg: dict[str, Any], err_text: str, silent_errors: bool
    ) -> None:
        self._polling_busy = False
        self.btn_collect.configure(state="normal")
        self.var_statusbar.set(f"Ошибка опроса «{host_cfg['name']}»: {err_text}")
        if not silent_errors:
            messagebox.showerror("Ошибка подключения к узлу", err_text, parent=self.root)

    def _update_dashboard(self, snapshot: dict[str, Any]) -> None:
        os_info = snapshot["os"]
        cpu = snapshot["cpu"]
        mem = snapshot["memory"]
        net = snapshot["network"]

        self.var_card_os_main.set(os_info["hostname"])
        self.var_card_os_sub.set(f"{os_info['os_name']} ({os_info['uptime_human']})")

        self.var_card_cpu_main.set(f"{cpu['usage_percent']} %")
        freq_txt = f"{int(cpu['freq_current_mhz'])} МГц" if cpu["freq_current_mhz"] else "н/д"
        self.var_card_cpu_sub.set(
            f"Ядра: {cpu['physical_cores']} физ. / {cpu['logical_cores']} лог. ({freq_txt})"
        )
        if self.pb_cpu is not None:
            self.pb_cpu["value"] = cpu["usage_percent"]

        self.var_card_ram_main.set(f"{mem['ram_used_gb']} / {mem['ram_total_gb']} ГБ")
        self.var_card_ram_sub.set(
            f"Занято {mem['ram_percent']}% | Своб. {mem['ram_available_gb']} ГБ"
        )
        if self.pb_ram is not None:
            self.pb_ram["value"] = mem["ram_percent"]

        self.var_card_net_main.set(f"{round(net['sent_mb'], 1)} / {round(net['recv_mb'], 1)} МБ")
        self.var_card_net_sub.set(f"Снимок: {snapshot['collected_at']}")

        # Вкладка 1: Общие сведения
        for item in self.overview_tree.get_children():
            self.overview_tree.delete(item)
        overview_rows = [
            ("Система", "Имя компьютера (Hostname)", os_info["hostname"]),
            ("Система", "Операционная система", os_info["os_name"]),
            ("Система", "Версия ядра / сборки", os_info["os_version"]),
            ("Система", "Архитектура", os_info["architecture"]),
            ("Система", "Основной IPv4-адрес", os_info["primary_ip"]),
            ("Система", "Время запуска ОС", os_info["boot_time"]),
            ("Система", "Время непрерывной работы", os_info["uptime_human"]),
            ("Система", "Версия Python на агенте", os_info["python_version"]),
            ("Процессор", "Модель / семейство ЦП", os_info["processor"]),
            ("Процессор", "Физические ядра", cpu["physical_cores"]),
            ("Процессор", "Логические потоки", cpu["logical_cores"]),
            ("Процессор", "Средняя загрузка ЦП", f"{cpu['usage_percent']} %"),
            (
                "Процессор",
                "Загрузка по ядрам",
                ", ".join(f"{val}%" for val in cpu["per_core_percent"]),
            ),
            ("Память", "Объём ОЗУ (всего / занято)", f"{mem['ram_total_gb']} ГБ / {mem['ram_used_gb']} ГБ ({mem['ram_percent']}%)"),
            ("Память", "Файл подкачки (Swap)", f"{mem['swap_used_gb']} ГБ / {mem['swap_total_gb']} ГБ ({mem['swap_percent']}%)"),
            ("Сеть", "Пакеты (отправлено / принято)", f"{net['packets_sent']} / {net['packets_recv']}"),
        ]
        for row in overview_rows:
            self.overview_tree.insert("", tk.END, values=row)

        # Вкладка 2: Диски
        for item in self.disks_tree.get_children():
            self.disks_tree.delete(item)
        for dsk in snapshot["disks"]:
            self.disks_tree.insert(
                "",
                tk.END,
                values=(
                    dsk["device"],
                    dsk["mountpoint"],
                    dsk["fstype"],
                    dsk["total_gb"],
                    dsk["used_gb"],
                    dsk["free_gb"],
                    f"{dsk['percent']}%",
                ),
            )

        # Вкладка 3: Сеть
        for item in self.net_tree.get_children():
            self.net_tree.delete(item)
        for iface in net["interfaces"]:
            self.net_tree.insert(
                "",
                tk.END,
                values=(
                    iface["name"],
                    "Активен" if iface["is_up"] else "Отключён",
                    iface["ipv4"],
                    iface["mac"],
                    iface["speed_mbps"] if iface["speed_mbps"] else "-",
                ),
            )

        # Вкладка 4: Процессы
        self._render_processes_table()

    def _render_processes_table(self) -> None:
        for item in self.proc_tree.get_children():
            self.proc_tree.delete(item)
        if not self.current_snapshot:
            return
        needle = self.var_proc_filter.get().strip().lower()
        for proc in self.current_snapshot.get("processes", []):
            if needle and needle not in proc["name"].lower():
                continue
            self.proc_tree.insert(
                "",
                tk.END,
                values=(
                    proc["pid"],
                    proc["name"],
                    proc["username"],
                    proc["cpu_percent"],
                    proc["memory_mb"],
                    proc["status"],
                ),
            )

    def _toggle_auto_poll(self) -> None:
        if self._auto_job is not None:
            self.root.after_cancel(self._auto_job)
            self._auto_job = None
        if self.var_auto.get():
            self._schedule_next_poll()

    def _schedule_next_poll(self) -> None:
        if not self.var_auto.get():
            return
        try:
            sec = max(5, int(self.var_interval.get()))
        except (ValueError, tk.TclError):
            sec = 10
        self.collect_selected_host(silent_errors=True)
        self._auto_job = self.root.after(sec * 1000, self._schedule_next_poll)

    def poll_all_hosts_dialog(self) -> None:
        if not self.hosts:
            messagebox.showinfo("Список пуст", "Сначала добавьте хотя бы один узел.", parent=self.root)
            return
        self.var_statusbar.set("Выполняется параллельный опрос всех узлов...")
        self.root.update_idletasks()
        results = self.client.poll_multiple_hosts(self.hosts, timeout=3.5)
        self.var_statusbar.set("Групповой опрос узлов завершён.")
        SummaryPollDialog(self.root, results)

    def export_current_report(self, fmt: str) -> None:
        if not self.current_snapshot:
            messagebox.showwarning(
                "Нет данных для экспорта",
                "Сначала выполните сбор системной информации с выбранного узла.",
                parent=self.root,
            )
            return

        ext_map = {
            "json": ("JSON-файлы", "*.json"),
            "csv": ("CSV-таблицы", "*.csv"),
            "html": ("HTML-страницы", "*.html"),
        }
        desc, pattern = ext_map[fmt]
        safe_name = self.current_snapshot["os"]["hostname"].replace(" ", "_")
        default_file = f"sysreport_{safe_name}.{fmt}"

        filepath = filedialog.asksaveasfilename(
            parent=self.root,
            title=f"Сохранение отчёта в формате {fmt.upper()}",
            initialfile=default_file,
            defaultextension=f".{fmt}",
            filetypes=[(desc, pattern), ("Все файлы", "*.*")],
        )
        if not filepath:
            return

        try:
            out_path = Path(filepath)
            if fmt == "json":
                self.exporter.export_json(self.current_snapshot, out_path)
            elif fmt == "csv":
                self.exporter.export_csv(self.current_snapshot, out_path)
            else:
                self.exporter.export_html(
                    self.current_snapshot, self.current_host_label, out_path
                )
            self.var_statusbar.set(f"Отчёт сохранён: {out_path}")
            messagebox.showinfo(
                "Экспорт завершён",
                f"Отчёт успешно сохранён в файл:\n{out_path}",
                parent=self.root,
            )
        except OSError as exc:
            messagebox.showerror(
                "Ошибка записи файла",
                f"Не удалось сохранить отчёт:\n{exc}",
                parent=self.root,
            )

    def on_close(self) -> None:
        if self._auto_job is not None:
            self.root.after_cancel(self._auto_job)
            self._auto_job = None
        if self.demo_agent and self.demo_agent.is_running:
            self.demo_agent.stop()
        self.root.destroy()
