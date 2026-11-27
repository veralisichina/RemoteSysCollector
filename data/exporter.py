"""Модуль экспорта собранной системной информации в JSON, CSV и HTML."""

from __future__ import annotations

import csv
import html
import json
import os
from pathlib import Path
from typing import Any


class ReportExporter:
    """Формирует и сохраняет отчёты по снимкам состояния удалённого ПК."""

    @staticmethod
    def export_json(snapshot: dict[str, Any], filepath: str | os.PathLike[str]) -> Path:
        """Сохраняет полный снимок метрик в структурированный JSON-файл."""
        out = Path(filepath)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    @staticmethod
    def export_csv(snapshot: dict[str, Any], filepath: str | os.PathLike[str]) -> Path:
        """Сохраняет сводные системные метрики и разделы дисков в CSV (UTF-8 BOM)."""
        out = Path(filepath)
        out.parent.mkdir(parents=True, exist_ok=True)

        os_info = snapshot.get("os", {})
        cpu = snapshot.get("cpu", {})
        mem = snapshot.get("memory", {})
        net = snapshot.get("network", {})

        rows: list[tuple[str, str, Any]] = [
            ("Общие", "Дата и время сбора", snapshot.get("collected_at", "-")),
            ("ОС", "Имя узла (Hostname)", os_info.get("hostname", "-")),
            ("ОС", "Операционная система", os_info.get("os_name", "-")),
            ("ОС", "Версия сборки", os_info.get("os_version", "-")),
            ("ОС", "Архитектура", os_info.get("architecture", "-")),
            ("ОС", "Основной IP-адрес", os_info.get("primary_ip", "-")),
            ("ОС", "Время работы (Uptime)", os_info.get("uptime_human", "-")),
            ("Процессор", "Модель ЦП", os_info.get("processor", "-")),
            ("Процессор", "Физические / логические ядра", f"{cpu.get('physical_cores', 0)} / {cpu.get('logical_cores', 0)}"),
            ("Процессор", "Загрузка ЦП (%)", cpu.get("usage_percent", 0)),
            ("Процессор", "Текущая частота (МГц)", cpu.get("freq_current_mhz", 0)),
            ("Память", "ОЗУ всего (ГБ)", mem.get("ram_total_gb", 0)),
            ("Память", "ОЗУ занято (ГБ)", mem.get("ram_used_gb", 0)),
            ("Память", "ОЗУ доступно (ГБ)", mem.get("ram_available_gb", 0)),
            ("Память", "Использование ОЗУ (%)", mem.get("ram_percent", 0)),
            ("Сеть", "Отправлено (МБ)", net.get("sent_mb", 0)),
            ("Сеть", "Принято (МБ)", net.get("recv_mb", 0)),
        ]

        for dsk in snapshot.get("disks", []):
            rows.append(
                (
                    "Диски",
                    f"Раздел {dsk.get('device', '')} ({dsk.get('fstype', '')})",
                    f"{dsk.get('used_gb', 0)} / {dsk.get('total_gb', 0)} ГБ ({dsk.get('percent', 0)}%)",
                )
            )

        for proc in snapshot.get("processes", [])[:15]:
            rows.append(
                (
                    "Процессы",
                    f"{proc.get('name', '')} (PID {proc.get('pid', '')})",
                    f"RAM {proc.get('memory_mb', 0)} МБ, CPU {proc.get('cpu_percent', 0)}%",
                )
            )

        with out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["Категория", "Параметр", "Значение"])
            for cat, param, val in rows:
                writer.writerow([cat, param, val])

        return out

    @staticmethod
    def export_html(
        snapshot: dict[str, Any],
        host_label: str,
        filepath: str | os.PathLike[str],
    ) -> Path:
        """Формирует наглядный автономный HTML-отчёт по состоянию компьютера."""
        out = Path(filepath)
        out.parent.mkdir(parents=True, exist_ok=True)

        esc = lambda v: html.escape(str(v))
        os_info = snapshot.get("os", {})
        cpu = snapshot.get("cpu", {})
        mem = snapshot.get("memory", {})
        net = snapshot.get("network", {})

        disk_rows = "".join(
            f"<tr><td>{esc(d.get('device'))}</td><td>{esc(d.get('mountpoint'))}</td>"
            f"<td>{esc(d.get('fstype'))}</td><td>{esc(d.get('total_gb'))}</td>"
            f"<td>{esc(d.get('used_gb'))}</td><td>{esc(d.get('free_gb'))}</td>"
            f"<td>{esc(d.get('percent'))}%</td></tr>"
            for d in snapshot.get("disks", [])
        )

        proc_rows = "".join(
            f"<tr><td>{esc(p.get('pid'))}</td><td>{esc(p.get('name'))}</td>"
            f"<td>{esc(p.get('username'))}</td><td>{esc(p.get('cpu_percent'))}%</td>"
            f"<td>{esc(p.get('memory_mb'))}</td><td>{esc(p.get('status'))}</td></tr>"
            for p in snapshot.get("processes", [])[:20]
        )

        doc = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Отчёт RemoteSysCollector — {esc(host_label)}</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 28px; color: #1e293b; background: #f8fafc; }}
    h1 {{ color: #0f172a; margin-bottom: 4px; }}
    .meta {{ color: #64748b; margin-bottom: 20px; }}
    .cards {{ display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 24px; }}
    .card {{ background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 18px; min-width: 210px; }}
    .card h3 {{ margin: 0 0 8px 0; font-size: 14px; color: #475569; }}
    .card .val {{ font-size: 22px; font-weight: bold; color: #1d4ed8; }}
    table {{ border-collapse: collapse; width: 100%; background: #ffffff; margin-bottom: 24px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; font-size: 13px; }}
    th {{ background: #e2e8f0; font-weight: 600; }}
    h2 {{ font-size: 17px; margin-top: 22px; color: #1e3a8a; }}
  </style>
</head>
<body>
  <h1>Отчёт о состоянии удалённого компьютера: {esc(host_label)}</h1>
  <div class="meta">Сформирован: {esc(snapshot.get('collected_at', '-'))} | Хост: {esc(os_info.get('hostname', '-'))} ({esc(os_info.get('primary_ip', '-'))})</div>

  <div class="cards">
    <div class="card"><h3>ОС и архитектура</h3><div class="val">{esc(os_info.get('os_name', '-'))} ({esc(os_info.get('architecture', '-'))})</div></div>
    <div class="card"><h3>Загрузка ЦП</h3><div class="val">{esc(cpu.get('usage_percent', 0))}%</div></div>
    <div class="card"><h3>Память ОЗУ</h3><div class="val">{esc(mem.get('ram_used_gb', 0))} / {esc(mem.get('ram_total_gb', 0))} ГБ ({esc(mem.get('ram_percent', 0))}%)</div></div>
    <div class="card"><h3>Время работы</h3><div class="val">{esc(os_info.get('uptime_human', '-'))}</div></div>
    <div class="card"><h3>Трафик (Отпр./Прин.)</h3><div class="val">{esc(net.get('sent_mb', 0))} / {esc(net.get('recv_mb', 0))} МБ</div></div>
  </div>

  <h2>Дисковые разделы</h2>
  <table>
    <tr><th>Устройство</th><th>Точка монтирования</th><th>ФС</th><th>Всего, ГБ</th><th>Занято, ГБ</th><th>Свободно, ГБ</th><th>Заполнение</th></tr>
    {disk_rows}
  </table>

  <h2>Наиболее ресурсоёмкие процессы (Топ-20)</h2>
  <table>
    <tr><th>PID</th><th>Имя процесса</th><th>Пользователь</th><th>ЦП, %</th><th>Память, МБ</th><th>Статус</th></tr>
    {proc_rows}
  </table>
</body>
</html>
"""
        out.write_text(doc, encoding="utf-8")
        return out
