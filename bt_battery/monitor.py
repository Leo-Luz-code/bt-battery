"""Leitura de bateria Bluetooth (BlueZ D-Bus + fallback UPower) e controle de alertas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional

AUDIO_ICONS = frozenset({
    "audio-headset",
    "audio-headphones",
    "audio-card",
    "audio-speakers",
})

DEFAULT_LOW_THRESHOLDS = (20, 10, 5)


@dataclass(frozen=True)
class BluetoothDevice:
    """Representa um dispositivo Bluetooth e seu estado de bateria."""

    path: str
    name: str
    address: str
    icon: str
    connected: bool
    battery: Optional[int]
    source: str = "bluez"

    @property
    def is_audio(self) -> bool:
        return self.icon in AUDIO_ICONS

    @property
    def status_label(self) -> str:
        if not self.connected:
            return "Desconectado"
        if self.battery is None:
            return "Conectado (sem info de bateria)"
        return f"{self.battery}%"


@dataclass(frozen=True)
class BatteryEvent:
    """Evento de notificação gerado pelo monitor."""

    device: BluetoothDevice
    kind: str  # "connected" | "low_battery"
    title: str
    body: str
    urgency: str = "normal"  # "low" | "normal" | "critical"


def _normalize_mac_from_path(path: str) -> str:
    """Extrai o endereço MAC de um object path BlueZ (ex: .../dev_AA_BB_CC_DD_EE_FF)."""
    last = path.rsplit("/", 1)[-1]
    if last.startswith("dev_"):
        return last[4:].replace("_", ":")
    return ""


def parse_bluez_objects(
    managed_objects: dict,
    upower_batteries: Optional[dict[str, int]] = None,
    only_audio: bool = True,
    only_connected: bool = False,
) -> list[BluetoothDevice]:
    """Converte objetos do ObjectManager do BlueZ em lista de BluetoothDevice."""
    upower_map = {k.upper(): v for k, v in (upower_batteries or {}).items()}
    devices: list[BluetoothDevice] = []

    for path, ifaces in managed_objects.items():
        dev_props = ifaces.get("org.bluez.Device1")
        if not dev_props:
            continue

        icon = str(dev_props.get("Icon", "") or "")
        if only_audio and icon not in AUDIO_ICONS:
            continue

        connected = bool(dev_props.get("Connected", False))
        if only_connected and not connected:
            continue

        address = str(dev_props.get("Address", "") or _normalize_mac_from_path(path)).upper()
        name = str(dev_props.get("Alias") or dev_props.get("Name") or address or "Dispositivo Bluetooth")

        batt_props = ifaces.get("org.bluez.Battery1")
        battery: Optional[int] = None
        source = "bluez"
        if batt_props and "Percentage" in batt_props:
            battery = int(batt_props["Percentage"])
        elif address and address in upower_map:
            battery = int(upower_map[address])
            source = "upower"

        devices.append(
            BluetoothDevice(
                path=str(path),
                name=name,
                address=address,
                icon=icon,
                connected=connected,
                battery=battery,
                source=source,
            )
        )

    devices.sort(key=lambda d: (not d.connected, d.name.lower()))
    return devices


def _read_upower_batteries(bus) -> dict[str, int]:
    """Lê porcentagens de bateria via UPower indexadas por endereço MAC (Serial)."""
    result: dict[str, int] = {}
    try:
        import dbus

        upower = bus.get_object("org.freedesktop.UPower", "/org/freedesktop/UPower")
        mgr = dbus.Interface(upower, "org.freedesktop.UPower")
        for dev_path in mgr.EnumerateDevices():
            obj = bus.get_object("org.freedesktop.UPower", dev_path)
            props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
            all_props = props.GetAll("org.freedesktop.UPower.Device")
            serial = str(all_props.get("Serial", "") or "").strip().upper()
            pct = all_props.get("Percentage")
            if serial and ":" in serial and pct is not None:
                result[serial] = int(round(float(pct)))
    except Exception:
        pass
    return result


def get_bluetooth_devices(
    only_audio: bool = True,
    only_connected: bool = False,
) -> list[BluetoothDevice]:
    """Consulta os dispositivos Bluetooth atuais no barramento D-Bus do sistema."""
    import dbus

    bus = dbus.SystemBus()
    bluez = bus.get_object("org.bluez", "/")
    mgr = dbus.Interface(bluez, "org.freedesktop.DBus.ObjectManager")
    managed_objects = mgr.GetManagedObjects()
    upower_map = _read_upower_batteries(bus)
    return parse_bluez_objects(
        managed_objects,
        upower_batteries=upower_map,
        only_audio=only_audio,
        only_connected=only_connected,
    )


class BatteryNotifier:
    """Gerencia estado de conexão e disparo único por limiar de bateria baixa."""

    def __init__(
        self,
        thresholds: Iterable[int] = DEFAULT_LOW_THRESHOLDS,
        notify_on_connect: bool = True,
    ) -> None:
        self.thresholds = tuple(sorted((int(t) for t in thresholds), reverse=True))
        self.notify_on_connect = notify_on_connect
        self._connected_state: dict[str, bool] = {}
        self._notified_thresholds: dict[str, set[int]] = {}

    def process(self, devices: Iterable[BluetoothDevice]) -> list[BatteryEvent]:
        """Avalia uma lista de dispositivos e retorna eventos a notificar."""
        events: list[BatteryEvent] = []
        seen_paths: set[str] = set()

        for dev in devices:
            seen_paths.add(dev.path)
            was_connected = self._connected_state.get(dev.path, False)
            self._connected_state[dev.path] = dev.connected

            if not dev.connected:
                self._notified_thresholds.pop(dev.path, None)
                continue

            just_connected = not was_connected
            if just_connected and self.notify_on_connect:
                if dev.battery is not None:
                    body = f"Bateria atual: {dev.battery}%"
                else:
                    body = "Dispositivo conectado (nível de bateria indisponível)"
                events.append(
                    BatteryEvent(
                        device=dev,
                        kind="connected",
                        title=f"{dev.name} conectado",
                        body=body,
                        urgency="normal",
                    )
                )

            if dev.battery is None:
                continue

            sent = self._notified_thresholds.setdefault(dev.path, set())
            # Limpa limiares maiores caso o fone tenha sido carregado acima deles
            for t in list(sent):
                if dev.battery > t + 2:
                    sent.discard(t)

            # Dispara o menor limiar aplicável ainda não notificado
            applicable = [t for t in self.thresholds if dev.battery <= t and t not in sent]
            if applicable:
                lowest = min(applicable)
                for t in applicable:
                    sent.add(t)
                urgency = "critical" if lowest <= 10 else "normal"
                events.append(
                    BatteryEvent(
                        device=dev,
                        kind="low_battery",
                        title=f"Bateria baixa: {dev.name}",
                        body=f"Restam apenas {dev.battery}% de bateria.",
                        urgency=urgency,
                    )
                )

        # Limpa dispositivos removidos
        for missing in set(self._connected_state) - seen_paths:
            self._connected_state.pop(missing, None)
            self._notified_thresholds.pop(missing, None)

        return events


def send_desktop_notification(
    event: BatteryEvent,
    notifier_fn: Optional[Callable[[str, str, str, str], None]] = None,
) -> None:
    """Envia notificação desktop usando libnotify (gi.repository.Notify) ou notify-send."""
    if notifier_fn is not None:
        notifier_fn(event.title, event.body, event.urgency, event.device.icon or "audio-headphones")
        return

    icon = event.device.icon or "audio-headphones"
    try:
        import gi

        gi.require_version("Notify", "0.7")
        from gi.repository import Notify

        if not Notify.is_initted():
            Notify.init("Monitor de Bateria Bluetooth")
        notif = Notify.Notification.new(event.title, event.body, icon)
        urgency_map = {
            "low": Notify.Urgency.LOW,
            "normal": Notify.Urgency.NORMAL,
            "critical": Notify.Urgency.CRITICAL,
        }
        notif.set_urgency(urgency_map.get(event.urgency, Notify.Urgency.NORMAL))
        notif.show()
        return
    except Exception:
        pass

    import subprocess

    subprocess.run(
        ["notify-send", "-u", event.urgency, "-i", icon, event.title, event.body],
        check=False,
    )
