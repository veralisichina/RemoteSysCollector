"""Модульные и интеграционные тесты приложения RemoteSysCollector."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from data.exporter import ReportExporter
from data.storage import HostStorage
from logic.agent_server import AgentService
from logic.collector import SystemCollector
from logic.remote_client import HostValidator, RemoteClient, RemoteConnectionError


def test_bytes_conversion_and_uptime() -> None:
    assert SystemCollector.bytes_to_gb(1024 ** 3) == 1.0
    assert SystemCollector.bytes_to_mb(5 * 1024 * 1024) == 5.0
    assert SystemCollector.format_uptime(3665) == "01 ч. 01 мин."
    assert SystemCollector.format_uptime(90061) == "1 дн. 01 ч. 01 мин."


def test_collector_snapshot_structure() -> None:
    collector = SystemCollector()
    snap = collector.collect_all(process_limit=5, cpu_interval=0.01)

    for key in ("collected_at", "os", "cpu", "memory", "disks", "network", "processes"):
        assert key in snap

    assert snap["os"]["hostname"] != ""
    assert 0.0 <= snap["cpu"]["usage_percent"] <= 100.0
    assert snap["memory"]["ram_total_gb"] > 0.0
    assert len(snap["processes"]) <= 5


def test_validator_valid_addresses_and_ports() -> None:
    ok1, _ = HostValidator.validate_host_entry("Сервер 1", "192.168.1.25", "8765")
    ok2, _ = HostValidator.validate_host_entry("Локальный", "localhost", 8080)
    ok3, _ = HostValidator.validate_host_entry("Узел ДНС", "srv-db01.corp.local", "65535")
    ok4, _ = HostValidator.validate_host_entry("IPv6 Loopback", "::1", "8765")
    assert ok1 and ok2 and ok3 and ok4


def test_validator_invalid_addresses() -> None:
    ok_empty, msg_empty = HostValidator.validate_address("")
    ok_http, msg_http = HostValidator.validate_address("http://192.168.1.1")
    ok_bad_ip, _ = HostValidator.validate_address("356.10.1.1")
    ok_space, _ = HostValidator.validate_address("my host")

    assert not ok_empty and "Введите" in msg_empty
    assert not ok_http and "http://" in msg_http
    assert not ok_bad_ip
    assert not ok_space


def test_validator_invalid_ports() -> None:
    for bad_port in ("", "0", "-10", "70000", "abc"):
        ok, _ = HostValidator.validate_port(bad_port)
        assert not ok


def test_agent_and_client_health_and_sysinfo() -> None:
    agent = AgentService(host="127.0.0.1", port=0, token="secret-key")
    port = agent.start_background()
    try:
        client = RemoteClient()
        ok, status_text = client.check_health("127.0.0.1", port, token="secret-key")
        assert ok
        assert "доступен" in status_text.lower()

        data = client.fetch_sysinfo("127.0.0.1", port, token="secret-key", limit=8)
        assert "os" in data and "cpu" in data and "memory" in data
        assert len(data["processes"]) <= 8
    finally:
        agent.stop()


def test_agent_rejects_wrong_token() -> None:
    agent = AgentService(host="127.0.0.1", port=0, token="top-secret")
    port = agent.start_background()
    try:
        client = RemoteClient()
        with pytest.raises(RemoteConnectionError) as exc_info:
            client.fetch_sysinfo("127.0.0.1", port, token="wrong-token")
        assert "401" in str(exc_info.value)
    finally:
        agent.stop()


def test_client_handles_unreachable_port() -> None:
    client = RemoteClient()
    with pytest.raises(RemoteConnectionError):
        client.fetch_sysinfo("127.0.0.1", 65431, timeout=0.5)


def test_poll_multiple_hosts_mixed() -> None:
    agent = AgentService(host="127.0.0.1", port=0, token="t1")
    port = agent.start_background()
    try:
        hosts = [
            {"name": "Активный узел", "address": "127.0.0.1", "port": port, "token": "t1"},
            {"name": "Выключенный узел", "address": "127.0.0.1", "port": 65432, "token": ""},
        ]
        results = RemoteClient().poll_multiple_hosts(hosts, timeout=0.8)
        assert len(results) == 2
        assert results[0]["online"] is True
        assert results[0]["snapshot"] is not None
        assert results[1]["online"] is False
        assert results[1]["snapshot"] is None
    finally:
        agent.stop()


def test_storage_crud_operations(tmp_path: Path) -> None:
    cfg_file = tmp_path / "hosts.json"
    storage = HostStorage(cfg_file)

    initial = storage.load_hosts()
    assert len(initial) == 1

    after_add = storage.add_host("Сервер 2", "10.0.0.12", 8765, "tok")
    assert len(after_add) == 2

    after_del = storage.remove_host(0)
    assert len(after_del) == 1
    assert after_del[0]["name"] == "Сервер 2"

    # Проверка устойчивости к повреждённому JSON
    cfg_file.write_text("{broken json", encoding="utf-8")
    recovered = storage.load_hosts()
    assert len(recovered) == 1


def test_export_json_and_csv(tmp_path: Path) -> None:
    snap = SystemCollector().collect_all(process_limit=5, cpu_interval=0.01)
    json_path = tmp_path / "report.json"
    csv_path = tmp_path / "report.csv"

    ReportExporter.export_json(snap, json_path)
    ReportExporter.export_csv(snap, csv_path)

    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["os"]["hostname"] == snap["os"]["hostname"]

    csv_text = csv_path.read_text(encoding="utf-8-sig")
    assert "Категория;Параметр;Значение" in csv_text
    assert "Операционная система" in csv_text


def test_export_html_escapes_special_chars(tmp_path: Path) -> None:
    snap = SystemCollector().collect_all(process_limit=3, cpu_interval=0.01)
    html_path = tmp_path / "report.html"
    ReportExporter.export_html(snap, "Узел <script>alert(1)</script>", html_path)

    html_text = html_path.read_text(encoding="utf-8")
    assert "<script>" not in html_text
    assert "&lt;script&gt;" in html_text
