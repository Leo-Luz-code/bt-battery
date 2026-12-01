"""Testes unitários para o monitor de bateria Bluetooth."""

import unittest

from bt_battery.cli import format_devices_table
from bt_battery.monitor import BatteryNotifier, BluetoothDevice, parse_bluez_objects


class TestParseBluezObjects(unittest.TestCase):
    def test_parses_audio_device_and_filters_non_audio(self):
        managed = {
            "/org/bluez/hci0/dev_00_11_22_33_44_55": {
                "org.bluez.Device1": {
                    "Name": "Headset Demo",
                    "Address": "00:11:22:33:44:55",
                    "Icon": "audio-headset",
                    "Connected": True,
                },
                "org.bluez.Battery1": {
                    "Percentage": 100,
                },
            },
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF": {
                "org.bluez.Device1": {
                    "Name": "Mouse BT",
                    "Address": "AA:BB:CC:DD:EE:FF",
                    "Icon": "input-mouse",
                    "Connected": True,
                },
                "org.bluez.Battery1": {
                    "Percentage": 70,
                },
            },
        }

        audio_only = parse_bluez_objects(managed, only_audio=True)
        self.assertEqual(len(audio_only), 1)
        self.assertEqual(audio_only[0].name, "Headset Demo")
        self.assertEqual(audio_only[0].battery, 100)
        self.assertTrue(audio_only[0].connected)

        all_devs = parse_bluez_objects(managed, only_audio=False)
        self.assertEqual(len(all_devs), 2)

    def test_upower_fallback_when_bluez_battery_missing(self):
        managed = {
            "/org/bluez/hci0/dev_11_22_33_44_55_66": {
                "org.bluez.Device1": {
                    "Name": "Fone Sem Battery1",
                    "Address": "11:22:33:44:55:66",
                    "Icon": "audio-headphones",
                    "Connected": True,
                },
            }
        }
        devs = parse_bluez_objects(
            managed,
            upower_batteries={"11:22:33:44:55:66": 45},
            only_audio=True,
        )
        self.assertEqual(len(devs), 1)
        self.assertEqual(devs[0].battery, 45)
        self.assertEqual(devs[0].source, "upower")


class TestBatteryNotifier(unittest.TestCase):
    def _make_dev(self, connected: bool, battery: int | None) -> BluetoothDevice:
        return BluetoothDevice(
            path="/org/bluez/hci0/dev_00_11_22_33_44_55",
            name="Headset Demo",
            address="00:11:22:33:44:55",
            icon="audio-headset",
            connected=connected,
            battery=battery,
        )

    def test_connect_and_low_battery_thresholds_without_duplicates(self):
        notifier = BatteryNotifier(thresholds=(20, 10, 5), notify_on_connect=True)

        # Conectou com 80%: apenas notificação de conexão
        events = notifier.process([self._make_dev(True, 80)])
        self.assertEqual([e.kind for e in events], ["connected"])
        self.assertIn("80%", events[0].body)

        # Continua em 80%: nada novo
        self.assertEqual(notifier.process([self._make_dev(True, 80)]), [])

        # Caiu para 20%: notifica bateria baixa (normal)
        events = notifier.process([self._make_dev(True, 20)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "low_battery")
        self.assertEqual(events[0].urgency, "normal")

        # Continua em 19%: não repete o alerta de 20%
        self.assertEqual(notifier.process([self._make_dev(True, 19)]), [])

        # Caiu para 10%: notifica crítico
        events = notifier.process([self._make_dev(True, 10)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].urgency, "critical")

        # Desconectou e reconectou com 15%: notifica conexão + limiar 20% novamente
        self.assertEqual(notifier.process([self._make_dev(False, None)]), [])
        events = notifier.process([self._make_dev(True, 15)])
        self.assertEqual([e.kind for e in events], ["connected", "low_battery"])

    def test_format_table(self):
        out = format_devices_table([self._make_dev(True, 75)])
        self.assertIn("Headset Demo", out)
        self.assertIn("75%", out)


if __name__ == "__main__":
    unittest.main()
