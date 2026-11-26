"""Хранилище списка удалённых компьютеров в формате JSON."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_HOSTS: list[dict[str, Any]] = [
    {
        "name": "Локальный агент (Демо)",
        "address": "127.0.0.1",
        "port": 8765,
        "token": "demo-token",
    }
]


class HostStorage:
    """Отвечает за чтение и сохранение списка контролируемых узлов."""

    def __init__(self, filepath: str | os.PathLike[str] = "hosts.json") -> None:
        self.filepath = Path(filepath)

    def load_hosts(self) -> list[dict[str, Any]]:
        """Загружает список узлов из JSON-файла либо возвращает список по умолчанию."""
        if not self.filepath.is_file():
            return [dict(item) for item in DEFAULT_HOSTS]

        try:
            raw = self.filepath.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                return [dict(item) for item in DEFAULT_HOSTS]

            cleaned: list[dict[str, Any]] = []
            for entry in parsed:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("name", "")).strip()
                address = str(entry.get("address", "")).strip()
                port = int(entry.get("port", 8765))
                token = str(entry.get("token", "")).strip()
                if name and address and 1 <= port <= 65535:
                    cleaned.append(
                        {
                            "name": name,
                            "address": address,
                            "port": port,
                            "token": token,
                        }
                    )
            return cleaned if cleaned else [dict(item) for item in DEFAULT_HOSTS]
        except (OSError, ValueError, json.JSONDecodeError):
            return [dict(item) for item in DEFAULT_HOSTS]

    def save_hosts(self, hosts: list[dict[str, Any]]) -> None:
        """Сохраняет переданный список узлов в JSON-файл."""
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(hosts, ensure_ascii=False, indent=2)
        self.filepath.write_text(content, encoding="utf-8")

    def add_host(
        self, name: str, address: str, port: int, token: str = ""
    ) -> list[dict[str, Any]]:
        """Добавляет новый узел в хранилище и возвращает обновлённый список."""
        hosts = self.load_hosts()
        hosts.append(
            {
                "name": name.strip(),
                "address": address.strip(),
                "port": int(port),
                "token": token.strip(),
            }
        )
        self.save_hosts(hosts)
        return hosts

    def remove_host(self, index: int) -> list[dict[str, Any]]:
        """Удаляет узел по индексу и сохраняет обновлённый список."""
        hosts = self.load_hosts()
        if 0 <= index < len(hosts):
            hosts.pop(index)
            self.save_hosts(hosts)
        return hosts
