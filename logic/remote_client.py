"""Сетевой клиент опроса удалённых узлов и валидатор параметров подключения."""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*$"
)


class RemoteConnectionError(Exception):
    """Исключение при ошибках связи или авторизации с удалённым агентом."""


class HostValidator:
    """Проверяет корректность введённых пользователем параметров узла."""

    @staticmethod
    def validate_address(address: str) -> tuple[bool, str]:
        addr = (address or "").strip()
        if not addr:
            return False, "Введите IP-адрес или доменное имя компьютера."
        if "://" in addr or "/" in addr:
            return False, "Укажите только IP-адрес или имя узла без протокола http://."
        if " " in addr:
            return False, "Адрес узла не должен содержать пробелов."

        # Проверка корректности IPv4/IPv6, если строка похожа на числовой IP
        if all(ch.isdigit() or ch == "." for ch in addr):
            try:
                ipaddress.IPv4Address(addr)
                return True, ""
            except ipaddress.AddressValueError:
                return False, f"Некорректный IPv4-адрес: «{addr}»."

        if addr.lower() == "localhost" or HOSTNAME_RE.match(addr):
            return True, ""

        try:
            ipaddress.IPv6Address(addr)
            return True, ""
        except ipaddress.AddressValueError:
            return False, f"Недопустимый формат адреса узла: «{addr}»."

    @staticmethod
    def validate_port(port_value: str | int) -> tuple[bool, str]:
        raw = str(port_value).strip()
        if not raw:
            return False, "Укажите номер TCP-порта агента (1–65535)."
        if not raw.isdigit():
            return False, "Порт должен быть целым положительным числом."
        port = int(raw)
        if not (1 <= port <= 65535):
            return False, "Номер порта должен находиться в диапазоне от 1 до 65535."
        return True, ""

    @classmethod
    def validate_host_entry(
        cls, name: str, address: str, port_value: str | int
    ) -> tuple[bool, str]:
        if not (name or "").strip():
            return False, "Введите отображаемое название узла."
        ok_addr, msg_addr = cls.validate_address(address)
        if not ok_addr:
            return False, msg_addr
        ok_port, msg_port = cls.validate_port(port_value)
        if not ok_port:
            return False, msg_port
        return True, ""


class RemoteClient:
    """Выполняет HTTP-запросы к удалённым агентам и агрегирует результаты."""

    @staticmethod
    def _format_host_for_url(address: str) -> str:
        addr = address.strip()
        if ":" in addr and not addr.startswith("["):
            return f"[{addr}]"
        return addr

    def _request_json(
        self,
        address: str,
        port: int,
        endpoint: str,
        token: str = "",
        timeout: float = 5.0,
    ) -> dict[str, Any]:
        host_part = self._format_host_for_url(address)
        url = f"http://{host_part}:{port}{endpoint}"
        headers = {"Accept": "application/json"}
        clean_token = (token or "").strip()
        if clean_token:
            headers["X-Auth-Token"] = clean_token

        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_data = resp.read().decode("utf-8")
                return json.loads(raw_data)
        except urllib.error.HTTPError as exc:
            err_msg = f"HTTP {exc.code}"
            try:
                err_body = json.loads(exc.read().decode("utf-8"))
                err_msg = err_body.get("message", err_msg)
            except Exception:
                pass
            if exc.code == 401:
                raise RemoteConnectionError(
                    "Отказ в доступе (401): проверьте токен авторизации узла."
                ) from exc
            raise RemoteConnectionError(f"Ошибка ответа агента: {err_msg}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as exc:
            raise RemoteConnectionError(
                f"Не удалось подключиться к {address}:{port}. "
                "Проверьте, что агент запущен и порт открыт."
            ) from exc
        except json.JSONDecodeError as exc:
            raise RemoteConnectionError(
                "Получен некорректный JSON-ответ от удалённого узла."
            ) from exc

    def check_health(
        self, address: str, port: int, token: str = "", timeout: float = 3.0
    ) -> tuple[bool, str]:
        """Проверяет доступность агента по маршруту /api/v1/health."""
        try:
            res = self._request_json(
                address=address,
                port=port,
                endpoint="/api/v1/health",
                token=token,
                timeout=timeout,
            )
            if res.get("status") == "ok":
                return True, "Узел доступен"
            return False, res.get("message", "Неизвестный ответ агента")
        except RemoteConnectionError as exc:
            return False, str(exc)

    def fetch_sysinfo(
        self,
        address: str,
        port: int,
        token: str = "",
        timeout: float = 5.0,
        limit: int = 30,
    ) -> dict[str, Any]:
        """Запрашивает полный снимок системной информации с удалённого ПК."""
        payload = self._request_json(
            address=address,
            port=port,
            endpoint=f"/api/v1/sysinfo?limit={int(limit)}",
            token=token,
            timeout=timeout,
        )
        if payload.get("status") != "ok" or "data" not in payload:
            raise RemoteConnectionError(
                payload.get("message", "Агент вернул неполные системные данные.")
            )
        return payload["data"]

    def poll_multiple_hosts(
        self, hosts: list[dict[str, Any]], timeout: float = 4.0
    ) -> list[dict[str, Any]]:
        """Параллельно опрашивает список удалённых узлов в пуле потоков."""
        if not hosts:
            return []

        results: list[dict[str, Any]] = []

        def _poll_one(host_cfg: dict[str, Any]) -> dict[str, Any]:
            try:
                data = self.fetch_sysinfo(
                    address=host_cfg["address"],
                    port=int(host_cfg["port"]),
                    token=host_cfg.get("token", ""),
                    timeout=timeout,
                )
                return {
                    "host": host_cfg,
                    "online": True,
                    "error": "",
                    "snapshot": data,
                }
            except Exception as exc:
                return {
                    "host": host_cfg,
                    "online": False,
                    "error": str(exc),
                    "snapshot": None,
                }

        max_workers = min(8, len(hosts))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {pool.submit(_poll_one, h): idx for idx, h in enumerate(hosts)}
            indexed: list[tuple[int, dict[str, Any]]] = []
            for fut in as_completed(future_map):
                indexed.append((future_map[fut], fut.result()))

        indexed.sort(key=lambda pair: pair[0])
        results = [item for _, item in indexed]
        return results
