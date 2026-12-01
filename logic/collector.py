"""Модуль сбора системной информации о компьютере на базе psutil."""

from __future__ import annotations

import datetime
import platform
import socket
import time
from typing import Any

import psutil


class SystemCollector:
    """Собирает сведения об ОС, процессоре, памяти, дисках, сети и процессах."""

    @staticmethod
    def bytes_to_gb(num_bytes: int | float) -> float:
        """Переводит байты в гигабайты с округлением до двух знаков."""
        return round(float(num_bytes) / (1024 ** 3), 2)

    @staticmethod
    def bytes_to_mb(num_bytes: int | float) -> float:
        """Переводит байты в мегабайты с округлением до двух знаков."""
        return round(float(num_bytes) / (1024 ** 2), 2)

    @staticmethod
    def format_uptime(seconds: float) -> str:
        """Форматирует время непрерывной работы системы в читаемый вид."""
        total = max(0, int(seconds))
        days, rem = divmod(total, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, _ = divmod(rem, 60)
        if days > 0:
            return f"{days} дн. {hours:02d} ч. {minutes:02d} мин."
        return f"{hours:02d} ч. {minutes:02d} мин."

    def get_os_info(self) -> dict[str, Any]:
        """Возвращает основные сведения об операционной системе и узле."""
        hostname = socket.gethostname()
        try:
            primary_ip = socket.gethostbyname(hostname)
        except OSError:
            primary_ip = "127.0.0.1"

        boot_ts = psutil.boot_time()
        uptime_sec = time.time() - boot_ts
        boot_dt = datetime.datetime.fromtimestamp(boot_ts).strftime("%Y-%m-%d %H:%M:%S")

        return {
            "hostname": hostname,
            "os_name": f"{platform.system()} {platform.release()}",
            "os_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor() or "Не определено",
            "python_version": platform.python_version(),
            "primary_ip": primary_ip,
            "boot_time": boot_dt,
            "uptime_seconds": int(uptime_sec),
            "uptime_human": self.format_uptime(uptime_sec),
        }

    def get_cpu_info(self, interval: float = 0.15) -> dict[str, Any]:
        """Возвращает показатели загрузки и частоты центрального процессора."""
        per_core = psutil.cpu_percent(interval=interval, percpu=True)
        overall = round(sum(per_core) / len(per_core), 1) if per_core else 0.0

        freq_cur = 0.0
        freq_max = 0.0
        try:
            freq = psutil.cpu_freq()
            if freq is not None:
                freq_cur = round(freq.current, 0)
                freq_max = round(freq.max, 0)
        except Exception:
            pass

        return {
            "physical_cores": psutil.cpu_count(logical=False) or 1,
            "logical_cores": psutil.cpu_count(logical=True) or 1,
            "usage_percent": overall,
            "per_core_percent": [round(val, 1) for val in per_core],
            "freq_current_mhz": freq_cur,
            "freq_max_mhz": freq_max,
        }

    def get_memory_info(self) -> dict[str, Any]:
        """Возвращает сведения об оперативной памяти и файле подкачки."""
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        return {
            "ram_total_gb": self.bytes_to_gb(vm.total),
            "ram_used_gb": self.bytes_to_gb(vm.used),
            "ram_available_gb": self.bytes_to_gb(vm.available),
            "ram_percent": round(vm.percent, 1),
            "swap_total_gb": self.bytes_to_gb(sw.total),
            "swap_used_gb": self.bytes_to_gb(sw.used),
            "swap_percent": round(sw.percent, 1),
        }

    def get_disks_info(self) -> list[dict[str, Any]]:
        """Возвращает список смонтированных дисковых разделов и их заполненность."""
        disks: list[dict[str, Any]] = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts.lower() or not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError):
                continue
            disks.append(
                {
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype,
                    "total_gb": self.bytes_to_gb(usage.total),
                    "used_gb": self.bytes_to_gb(usage.used),
                    "free_gb": self.bytes_to_gb(usage.free),
                    "percent": round(usage.percent, 1),
                }
            )
        return disks

    def get_network_info(self) -> dict[str, Any]:
        """Возвращает статистику сетевого ввода-вывода и список интерфейсов."""
        counters = psutil.net_io_counters()
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()

        interfaces: list[dict[str, Any]] = []
        for iface_name, addr_list in addrs.items():
            ipv4_list = []
            mac_addr = "-"
            for item in addr_list:
                if item.family == socket.AF_INET:
                    ipv4_list.append(item.address)
                elif str(item.family).endswith("AF_LINK") or item.family == getattr(
                    psutil, "AF_LINK", -1
                ):
                    mac_addr = item.address

            st = stats.get(iface_name)
            interfaces.append(
                {
                    "name": iface_name,
                    "is_up": bool(st.isup) if st else False,
                    "speed_mbps": int(st.speed) if st and st.speed else 0,
                    "ipv4": ", ".join(ipv4_list) if ipv4_list else "-",
                    "mac": mac_addr,
                }
            )

        return {
            "sent_mb": self.bytes_to_mb(counters.bytes_sent) if counters else 0.0,
            "recv_mb": self.bytes_to_mb(counters.bytes_recv) if counters else 0.0,
            "packets_sent": int(counters.packets_sent) if counters else 0,
            "packets_recv": int(counters.packets_recv) if counters else 0,
            "interfaces": interfaces,
        }

    def get_processes_info(self, limit: int = 30) -> list[dict[str, Any]]:
        """Возвращает список наиболее ресурсоёмких процессов по памяти."""
        candidates: list[tuple[float, psutil.Process, dict[str, Any]]] = []
        attrs = ["pid", "name", "status", "cpu_percent", "memory_info"]
        for proc in psutil.process_iter(attrs=attrs):
            try:
                info = proc.info
                mem_info = info.get("memory_info")
                rss_mb = self.bytes_to_mb(mem_info.rss) if mem_info else 0.0
                candidates.append((rss_mb, proc, info))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        candidates.sort(key=lambda item: item[0], reverse=True)
        proc_list: list[dict[str, Any]] = []
        for rss_mb, proc_obj, info in candidates[: max(1, limit)]:
            try:
                username = proc_obj.username() or "-"
                if "\\" in username:
                    username = username.split("\\")[-1]
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                username = "-"
            proc_list.append(
                {
                    "pid": int(info["pid"]),
                    "name": str(info.get("name") or "unknown"),
                    "username": username,
                    "status": str(info.get("status") or "-"),
                    "cpu_percent": round(float(info.get("cpu_percent") or 0.0), 1),
                    "memory_mb": rss_mb,
                }
            )
        return proc_list

    def collect_all(self, process_limit: int = 30, cpu_interval: float = 0.05) -> dict[str, Any]:
        """Формирует полный снимок системной информации в виде словаря."""
        return {
            "collected_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "os": self.get_os_info(),
            "cpu": self.get_cpu_info(interval=cpu_interval),
            "memory": self.get_memory_info(),
            "disks": self.get_disks_info(),
            "network": self.get_network_info(),
            "processes": self.get_processes_info(limit=process_limit),
        }
