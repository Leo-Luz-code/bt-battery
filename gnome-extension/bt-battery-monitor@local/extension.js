import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const AUDIO_ICONS = new Set([
    'audio-headset',
    'audio-headphones',
    'audio-card',
    'audio-speakers',
]);

const LOW_THRESHOLDS = [20, 10, 5];

const BluetoothBatteryIndicator = GObject.registerClass(
class BluetoothBatteryIndicator extends PanelMenu.Button {
    _init(settings) {
        super._init(0.0, 'Monitor de Bateria Bluetooth');

        this._settings = settings;
        this._devices = new Map();
        this._connectedState = new Map();
        this._notifiedThresholds = new Map();
        this._initialLoadDone = false;
        this._notificationsEnabled = this._settings.get_boolean('notifications-enabled');
        this._showPercentInBar = this._settings.get_boolean('show-percent-in-bar');
        this._dbusSignals = [];
        this._settingsSignals = [];
        this._refreshTimeoutId = 0;

        this._box = new St.BoxLayout({
            style_class: 'panel-status-menu-box bt-battery-box',
        });

        this._icon = new St.Icon({
            icon_name: 'audio-headphones-symbolic',
            style_class: 'system-status-icon bt-battery-icon-disconnected',
        });
        this._box.add_child(this._icon);

        this._label = new St.Label({
            text: '',
            y_align: Clutter.ActorAlign.CENTER,
            style_class: 'bt-battery-panel-label',
            visible: false,
        });
        this._box.add_child(this._label);

        this.add_child(this._box);

        // Tooltip flutuante exibido ao passar o mouse sobre o ícone
        this._tooltip = new St.Label({
            style_class: 'bt-battery-tooltip',
            text: 'Carregando...',
            visible: false,
        });
        Main.uiGroup.add_child(this._tooltip);

        this.connect('notify::hover', () => this._onHoverChanged());
        this.menu.connect('open-state-changed', (_menu, isOpen) => {
            if (isOpen)
                this._hideTooltip();
        });

        this._buildMenu();
        this._subscribeBluez();
        this._refreshDevices();

        // Fallback periódico leve (60s) caso algum dispositivo atualize sem sinal
        this._refreshTimeoutId = GLib.timeout_add_seconds(
            GLib.PRIORITY_DEFAULT,
            60,
            () => {
                this._refreshDevices();
                return GLib.SOURCE_CONTINUE;
            }
        );
    }

    _buildMenu() {
        this._devicesSection = new PopupMenu.PopupMenuSection();
        this.menu.addMenuItem(this._devicesSection);

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._showPctSwitch = new PopupMenu.PopupSwitchMenuItem(
            'Mostrar % na barra',
            this._showPercentInBar
        );
        this._showPctSwitch.connect('toggled', (_item, state) => {
            this._showPercentInBar = state;
            this._settings.set_boolean('show-percent-in-bar', state);
            this._updateUI();
        });
        this.menu.addMenuItem(this._showPctSwitch);

        this._notifySwitch = new PopupMenu.PopupSwitchMenuItem(
            'Notificações de bateria',
            this._notificationsEnabled
        );
        this._notifySwitch.connect('toggled', (_item, state) => {
            this._notificationsEnabled = state;
            this._settings.set_boolean('notifications-enabled', state);
        });
        this.menu.addMenuItem(this._notifySwitch);

        this._settingsSignals.push(
            this._settings.connect('changed::show-percent-in-bar', () => {
                const value = this._settings.get_boolean('show-percent-in-bar');
                this._showPercentInBar = value;
                if (this._showPctSwitch.state !== value)
                    this._showPctSwitch.setToggleState(value);
                this._updateUI();
            })
        );

        this._settingsSignals.push(
            this._settings.connect('changed::notifications-enabled', () => {
                const value = this._settings.get_boolean('notifications-enabled');
                this._notificationsEnabled = value;
                if (this._notifySwitch.state !== value)
                    this._notifySwitch.setToggleState(value);
            })
        );

        const refreshItem = new PopupMenu.PopupMenuItem('Atualizar agora');
        refreshItem.connect('activate', () => this._refreshDevices());
        this.menu.addMenuItem(refreshItem);
    }

    _subscribeBluez() {
        const bus = Gio.DBus.system;

        this._dbusSignals.push(
            bus.signal_subscribe(
                'org.bluez',
                'org.freedesktop.DBus.Properties',
                'PropertiesChanged',
                null,
                null,
                Gio.DBusSignalFlags.NONE,
                (_conn, _sender, path, _iface, _signal, params) => {
                    const [ifaceName] = params.recursiveUnpack();
                    if (ifaceName === 'org.bluez.Device1' || ifaceName === 'org.bluez.Battery1')
                        this._refreshDevices();
                }
            )
        );

        this._dbusSignals.push(
            bus.signal_subscribe(
                'org.bluez',
                'org.freedesktop.DBus.ObjectManager',
                'InterfacesAdded',
                '/',
                null,
                Gio.DBusSignalFlags.NONE,
                () => this._refreshDevices()
            )
        );

        this._dbusSignals.push(
            bus.signal_subscribe(
                'org.bluez',
                'org.freedesktop.DBus.ObjectManager',
                'InterfacesRemoved',
                '/',
                null,
                Gio.DBusSignalFlags.NONE,
                () => this._refreshDevices()
            )
        );
    }

    _refreshDevices() {
        Gio.DBus.system.call(
            'org.bluez',
            '/',
            'org.freedesktop.DBus.ObjectManager',
            'GetManagedObjects',
            null,
            new GLib.VariantType('(a{oa{sa{sv}}})'),
            Gio.DBusCallFlags.NONE,
            5000,
            null,
            (conn, res) => {
                try {
                    const reply = conn.call_finish(res);
                    const [managedObjects] = reply.recursiveUnpack();
                    this._applyManagedObjects(managedObjects);
                } catch (_e) {
                    // BlueZ pode estar indisponível temporariamente
                }
            }
        );
    }

    _applyManagedObjects(managedObjects) {
        const nextDevices = new Map();

        for (const [path, ifaces] of Object.entries(managedObjects)) {
            const devProps = ifaces['org.bluez.Device1'];
            if (!devProps)
                continue;

            const icon = devProps.Icon ? String(devProps.Icon) : '';
            if (!AUDIO_ICONS.has(icon))
                continue;

            const connected = Boolean(devProps.Connected);
            const address = devProps.Address ? String(devProps.Address) : '';
            const name = String(devProps.Alias || devProps.Name || address || 'Fone Bluetooth');

            let battery = null;
            const battProps = ifaces['org.bluez.Battery1'];
            if (battProps && battProps.Percentage !== undefined)
                battery = Number(battProps.Percentage);

            nextDevices.set(path, {path, name, address, icon, connected, battery});
        }

        this._devices = nextDevices;
        this._processNotifications();
        this._initialLoadDone = true;
        this._updateUI();
    }

    _processNotifications() {
        const seen = new Set();

        for (const [path, dev] of this._devices.entries()) {
            seen.add(path);
            const wasConnected = this._connectedState.get(path) ?? false;
            this._connectedState.set(path, dev.connected);

            if (!dev.connected) {
                this._notifiedThresholds.delete(path);
                continue;
            }

            if (this._initialLoadDone && this._notificationsEnabled && !wasConnected) {
                const body = dev.battery !== null
                    ? `Bateria atual: ${dev.battery}%`
                    : 'Dispositivo conectado (nível de bateria indisponível)';
                Main.notify(`${dev.name} conectado`, body);
            }

            if (dev.battery === null || !this._notificationsEnabled)
                continue;

            let sent = this._notifiedThresholds.get(path);
            if (!sent) {
                sent = new Set();
                this._notifiedThresholds.set(path, sent);
            }

            for (const t of Array.from(sent)) {
                if (dev.battery > t + 2)
                    sent.delete(t);
            }

            const applicable = LOW_THRESHOLDS.filter(t => dev.battery <= t && !sent.has(t));
            if (applicable.length > 0) {
                for (const t of applicable)
                    sent.add(t);
                Main.notify(
                    `Bateria baixa: ${dev.name}`,
                    `Restam apenas ${dev.battery}% de bateria.`
                );
            }
        }

        for (const oldPath of Array.from(this._connectedState.keys())) {
            if (!seen.has(oldPath)) {
                this._connectedState.delete(oldPath);
                this._notifiedThresholds.delete(oldPath);
            }
        }
    }

    _getConnectedAudioDevices() {
        return Array.from(this._devices.values())
            .filter(d => d.connected)
            .sort((a, b) => a.name.localeCompare(b.name));
    }

    _updateUI() {
        const connected = this._getConnectedAudioDevices();

        this._icon.remove_style_class_name('bt-battery-icon-disconnected');
        this._icon.remove_style_class_name('bt-battery-icon-low');
        this._icon.remove_style_class_name('bt-battery-icon-critical');

        if (connected.length === 0) {
            this._icon.icon_name = 'audio-headphones-symbolic';
            this._icon.add_style_class_name('bt-battery-icon-disconnected');
            this._label.visible = false;
            this._tooltip.text = 'Nenhum fone Bluetooth conectado';
        } else {
            const primary = connected[0];
            this._icon.icon_name = primary.icon === 'audio-headset'
                ? 'audio-headset-symbolic'
                : 'audio-headphones-symbolic';

            const batteries = connected.map(d => d.battery).filter(b => b !== null);
            const minBattery = batteries.length > 0 ? Math.min(...batteries) : null;

            if (minBattery !== null && minBattery <= 10)
                this._icon.add_style_class_name('bt-battery-icon-critical');
            else if (minBattery !== null && minBattery <= 20)
                this._icon.add_style_class_name('bt-battery-icon-low');

            if (this._showPercentInBar && primary.battery !== null) {
                this._label.text = `${primary.battery}%`;
                this._label.visible = true;
            } else {
                this._label.visible = false;
            }

            this._tooltip.text = connected
                .map(d => d.battery !== null
                    ? `${d.name}: ${d.battery}%`
                    : `${d.name}: Conectado (sem info de bateria)`)
                .join('\n');
        }

        // Atualiza lista no menu
        this._devicesSection.removeAll();
        if (connected.length === 0) {
            const emptyItem = new PopupMenu.PopupMenuItem('Nenhum fone conectado', {
                reactive: false,
            });
            this._devicesSection.addMenuItem(emptyItem);
        } else {
            for (const dev of connected) {
                const pctText = dev.battery !== null ? `${dev.battery}%` : 'N/D';
                const item = new PopupMenu.PopupMenuItem(`${dev.name} — ${pctText}`, {
                    reactive: false,
                });
                this._devicesSection.addMenuItem(item);
            }
        }

        if (this.hover && !this.menu.isOpen)
            this._positionTooltip();
    }

    _onHoverChanged() {
        if (this.hover && !this.menu.isOpen) {
            this._positionTooltip();
            this._tooltip.visible = true;
        } else {
            this._hideTooltip();
        }
    }

    _positionTooltip() {
        const [x, y] = this.get_transformed_position();
        const [w, h] = this.get_transformed_size();
        const monitor = Main.layoutManager.findMonitorForActor(this);

        this._tooltip.ensure_style();
        const [, natWidth] = this._tooltip.get_preferred_width(-1);

        let targetX = Math.round(x + w / 2 - natWidth / 2);
        const targetY = Math.round(y + h + 6);

        if (monitor) {
            const maxX = monitor.x + monitor.width - natWidth - 8;
            targetX = Math.max(monitor.x + 8, Math.min(targetX, maxX));
        }

        this._tooltip.set_position(targetX, targetY);
    }

    _hideTooltip() {
        if (this._tooltip)
            this._tooltip.visible = false;
    }

    destroy() {
        if (this._refreshTimeoutId) {
            GLib.source_remove(this._refreshTimeoutId);
            this._refreshTimeoutId = 0;
        }

        for (const id of this._dbusSignals)
            Gio.DBus.system.signal_unsubscribe(id);
        this._dbusSignals = [];

        if (this._settings) {
            for (const id of this._settingsSignals)
                this._settings.disconnect(id);
            this._settingsSignals = [];
            this._settings = null;
        }

        if (this._tooltip) {
            this._tooltip.destroy();
            this._tooltip = null;
        }

        super.destroy();
    }
});

export default class BluetoothBatteryExtension extends Extension {
    enable() {
        this._indicator = new BluetoothBatteryIndicator(this.getSettings());
        Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
    }

    disable() {
        if (this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }
    }
}
