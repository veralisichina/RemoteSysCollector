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
        default="",
        help="Секретный токен доступа X-Auth-Token (необязательно)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not (1 <= args.port <= 65535):
        print("Ошибка: порт должен находиться в диапазоне 1..65535.", file=sys.stderr)
        return 1

    service = AgentService(host=args.host, port=args.port, token=args.token)
    auth_mode = "включена (X-Auth-Token)" if args.token.strip() else "отключена"
    print(f"Агент RemoteSysCollector запущен на http://{args.host}:{args.port}")
    print(f"Проверка токена: {auth_mode}. Для остановки нажмите Ctrl+C.")
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        print("\nРабота агента остановлена пользователем.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
