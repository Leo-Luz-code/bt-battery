"""Interface de linha de comando para o monitor de bateria Bluetooth."""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from dataclasses import asdict
from typing import Optional

from .monitor import (
    DEFAULT_LOW_THRESHOLDS,
    BatteryNotifier,
    BluetoothDevice,
    get_bluetooth_devices,
    send_desktop_notification,
)


def _battery_bar(pct: Optional[int], width: int = 16) -> str:
    if pct is None:
        return "[      N/D      ]"
    filled = max(0, min(width, round((pct / 100) * width)))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def format_devices_table(devices: list[BluetoothDevice]) -> str:
    if not devices:
        return "Nenhum dispositivo de áudio Bluetooth encontrado."
    lines: list[str] = []
    for dev in devices:
        state = "Conectado" if dev.connected else "Desconectado"
        pct = f"{dev.battery}%" if dev.battery is not None else "N/D"
        bar = _battery_bar(dev.battery) if dev.connected else ""
        suffix = f" {bar} {pct}" if dev.connected else ""
        lines.append(f"- {dev.name} ({dev.address}) — {state}{suffix}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bt-battery",
        description="Monitora a porcentagem de bateria de fones Bluetooth conectados.",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Atualiza continuamente no terminal.",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Executa em modo daemon enviando notificações desktop.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=10.0,
        help="Intervalo de verificação em segundos (padrão: 10s).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Inclui todos os dispositivos Bluetooth (não apenas áudio).",
    )
    parser.add_argument(
        "--connected-only",
        action="store_true",
        help="Mostra apenas dispositivos conectados.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime a saída em formato JSON.",
    )
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Envia notificações desktop no modo --watch.",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    only_audio = not args.all

    if not args.watch and not args.daemon:
        devices = get_bluetooth_devices(only_audio=only_audio, only_connected=args.connected_only)
        if args.json:
            print(json.dumps([asdict(d) for d in devices], ensure_ascii=False, indent=2))
        else:
            print(format_devices_table(devices))
        return 0

    running = True

    def _stop(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    notifier = BatteryNotifier(thresholds=DEFAULT_LOW_THRESHOLDS, notify_on_connect=True)
    # No daemon/watch inicial, já processa o estado atual para notificar fone conectado
    while running:
        devices = get_bluetooth_devices(only_audio=only_audio, only_connected=args.connected_only)
        if args.daemon or args.notify:
            for event in notifier.process(devices):
                send_desktop_notification(event)

        if args.watch:
            if args.json:
                print(json.dumps([asdict(d) for d in devices], ensure_ascii=False), flush=True)
            else:
                sys.stdout.write("\033[2J\033[H")
                print("Monitor de Bateria Bluetooth (Ctrl+C para sair)\n")
                print(format_devices_table(devices))
                sys.stdout.flush()

        for _ in range(max(1, int(args.interval * 2))):
            if not running:
                break
            time.sleep(0.5)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
