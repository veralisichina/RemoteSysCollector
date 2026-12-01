"""Консольный скрипт запуска агента на удалённом компьютере."""

from __future__ import annotations

import argparse
import sys

from logic.agent_server import AgentService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Агент сбора системной информации RemoteSysCollector"
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Сетевой интерфейс прослушивания (по умолчанию 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="TCP-порт агента (по умолчанию 8765)",
    )
    parser.add_argument(
        "--token",
        default="demo-token",
        help="Секретный токен доступа X-Auth-Token (по умолчанию demo-token)",
    )
    return parser.parse_args()


def _detect_lan_ip() -> str:
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> int:
    args = parse_args()
    if not (1 <= args.port <= 65535):
        print("Ошибка: порт должен находиться в диапазоне 1..65535.", file=sys.stderr)
        return 1

    lan_ip = _detect_lan_ip()
    service = AgentService(host=args.host, port=args.port, token=args.token)
    auth_mode = f"включена (токен: {args.token.strip()})" if args.token.strip() else "отключена"
    print("=" * 62)
    print("  Агент RemoteSysCollector успешно запущен!")
    print(f"  IP-адрес этого ПК в локальной сети: {lan_ip}")
    print(f"  Порт подключения:                   {args.port}")
    print(f"  Проверка токена:                    {auth_mode}")
    print("  Введите эти данные в окне «+ Добавить» на главном ПК.")
    print("  Для остановки агента закройте окно или нажмите Ctrl+C.")
    print("=" * 62)
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        print("\nРабота агента остановлена пользователем.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
