"""Monitor de bateria para fones Bluetooth via BlueZ D-Bus e UPower."""

from .monitor import (
    AUDIO_ICONS,
    DEFAULT_LOW_THRESHOLDS,
    BatteryEvent,
    BatteryNotifier,
    BluetoothDevice,
    get_bluetooth_devices,
)

__all__ = [
    "AUDIO_ICONS",
    "DEFAULT_LOW_THRESHOLDS",
    "BatteryEvent",
    "BatteryNotifier",
    "BluetoothDevice",
    "get_bluetooth_devices",
]
