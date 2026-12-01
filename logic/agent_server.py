"""HTTP-сервер агента для удалённой передачи системной информации."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from logic.collector import SystemCollector


class _AgentRequestHandler(BaseHTTPRequestHandler):
    """Обработчик входящих HTTP-запросов от клиентского приложения."""

    collector: SystemCollector = SystemCollector()
    auth_token: str = ""

    def log_message(self, format: str, *args: Any) -> None:
        """Отключает стандартный консольный вывод для тихой работы в фоне."""
        return

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return

    def _check_auth(self) -> bool:
        expected = (self.auth_token or "").strip()
        if not expected:
            return True
        received = (self.headers.get("X-Auth-Token") or "").strip()
        return received == expected

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")

        if not self._check_auth():
            self._send_json(
                401,
                {
                    "status": "error",
                    "message": "Ошибка авторизации: неверный или пустой X-Auth-Token.",
                },
            )
            return

        if route == "/api/v1/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service": "RemoteSysCollector Agent",
                    "version": "1.0.0",
                },
            )
            return

        if route == "/api/v1/sysinfo":
            params = parse_qs(parsed.query)
            try:
                limit = int(params.get("limit", ["30"])[0])
                limit = max(5, min(limit, 200))
            except ValueError:
                limit = 30

            try:
                snapshot = self.collector.collect_all(process_limit=limit)
                self._send_json(200, {"status": "ok", "data": snapshot})
            except Exception as exc:
                self._send_json(
                    500,
                    {
                        "status": "error",
                        "message": f"Внутренняя ошибка агента: {exc}",
                    },
                )
            return

        self._send_json(
            404,
            {"status": "error", "message": f"Неизвестный маршрут: {parsed.path}"},
        )


class AgentService:
    """Управляет жизненным циклом HTTP-агента в основном или фоновом потоке."""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765, token: str = "") -> None:
        self.host = host
        self.port = port
        self.token = token.strip()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    @property
    def actual_port(self) -> int:
        if self._server is not None:
            return int(self._server.server_address[1])
        return self.port

    def _build_handler(self) -> type[_AgentRequestHandler]:
        token_val = self.token
        shared_collector = SystemCollector()

        class BoundHandler(_AgentRequestHandler):
            collector = shared_collector
            auth_token = token_val

        return BoundHandler

    def start_background(self) -> int:
        """Запускает HTTP-агент в фоновом потоке и возвращает занятый порт."""
        if self.is_running:
            return self.actual_port
        handler_cls = self._build_handler()
        self._server = ThreadingHTTPServer((self.host, self.port), handler_cls)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="RemoteSysAgentThread",
            daemon=True,
        )
        self._thread.start()
        return self.actual_port

    def serve_forever(self) -> None:
        """Запускает блокирующий цикл обработки запросов для CLI-режима."""
        handler_cls = self._build_handler()
        self._server = ThreadingHTTPServer((self.host, self.port), handler_cls)
        try:
            self._server.serve_forever()
        finally:
            self._server.server_close()
            self._server = None

    def stop(self) -> None:
        """Корректно останавливает фоновый сервер агента."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
