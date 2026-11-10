// SPDX-License-Identifier: BSD-3-Clause
// Copyright 2026 the Ubuntu OnePlus Pad 4 (iceland) port contributors
//
// Flashlight for the rear flash of the OnePlus Pad 4: a Quick Settings toggle
// plus a brightness slider shown while the torch is lit. The LED is the warm
// die yellow:flash-0 of leds-qcom-flash (board DT = the Fedora iceland port's
// 0031, our 0125); its brightness 1..255 maps to 10..500 mA (stock's DT
// ceiling, enforced by the kernel). This unit has no working second die.
//
// Writes go through org.freedesktop.login1.Session.SetBrightness("leds", ...)
// on the user's graphical session: logind accepts them only from the owner of
// the active session on the LED's seat, so no privileged helper and no
// permission rule are needed. Reads use the world-readable sysfs attribute.
//
// Off paths: the toggle, the slider's icon, the auto-off timer, logind's
// PrepareForSleep, and disable() (GNOME disables extensions on the lock screen
// and at session end). The device package adds system-sleep and
// system-shutdown hooks as well. Settings: /etc/iceland/torch.conf.

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {QuickSlider, QuickToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const CONF = '/etc/iceland/torch.conf';
const DEFAULTS = {
    level: 128, leds: ['yellow:flash-0'],
    autoOffMinutes: 10, highLevel: 153, highAutoOffMinutes: 2,
};
const ICON_ON = 'torch-enabled-symbolic';
const ICON_OFF = 'torch-disabled-symbolic';
const CEILING_MA = 500; // led-max-microamp of the DT node, per die (two channels)
const APPLY_MS = 40;    // at most one logind write per slider step this often

function readConf() {
    const conf = {...DEFAULTS};
    const kf = new GLib.KeyFile();
    try {
        kf.load_from_file(CONF, GLib.KeyFileFlags.NONE);
    } catch (e) {
        return conf;
    }
    const int = (key, field, min, max) => {
        try {
            conf[field] = Math.min(max, Math.max(min, kf.get_integer('torch', key)));
        } catch (e) {}
    };
    int('level', 'level', 1, 255);
    int('auto-off-minutes', 'autoOffMinutes', 0, 1440);
    int('high-level', 'highLevel', 1, 256);
    int('high-auto-off-minutes', 'highAutoOffMinutes', 0, 1440);
    try {
        const leds = kf.get_string_list('torch', 'leds').filter(n => n.length > 0);
        if (leds.length > 0)
            conf.leds = leds;
    } catch (e) {}
    return conf;
}

// The current one die really gets, by the driver's integer arithmetic
// (leds-qcom-flash.c: split over two channels, 5 mA steps per channel).
function levelToMa(level) {
    if (level <= 0)
        return 0;
    const ma = Math.floor(level * CEILING_MA / 255);
    const perChannelUa = Math.floor(ma * 1000 / 2) + 1;
    const itarget = perChannelUa > 5000 ? Math.floor(perChannelUa / 5000) - 1 : 0;
    return (itarget + 1) * 5 * 2;
}

function ledPresent(name) {
    return GLib.file_test(`/sys/class/leds/${name}/brightness`, GLib.FileTest.EXISTS);
}

function readBrightness(name) {
    try {
        const [ok, bytes] = GLib.file_get_contents(`/sys/class/leds/${name}/brightness`);
        if (!ok)
            return 0;
        return parseInt(new TextDecoder().decode(bytes), 10) || 0;
    } catch (e) {
        return 0;
    }
}

// The session SetBrightness must go to: the user's graphical (display) session.
// gnome-shell runs under the user manager, whose own session has no seat, so
// "session/auto" is only the fallback.
let sessionPath = '/org/freedesktop/login1/session/auto';

function resolveSession() {
    try {
        const reply = Gio.DBus.system.call_sync('org.freedesktop.login1',
            '/org/freedesktop/login1/user/self', 'org.freedesktop.DBus.Properties', 'Get',
            new GLib.Variant('(ss)', ['org.freedesktop.login1.User', 'Display']),
            null, Gio.DBusCallFlags.NONE, 2000, null);
        const [, path] = reply.deepUnpack()[0].deepUnpack();
        if (path && path !== '/')
            sessionPath = path;
    } catch (e) {
        console.warn(`iceland-torch: no display session (${e.message}); using session/auto`);
    }
}

function setBrightness(name, value, callback) {
    Gio.DBus.system.call(
        'org.freedesktop.login1',
        sessionPath,
        'org.freedesktop.login1.Session',
        'SetBrightness',
        new GLib.Variant('(ssu)', ['leds', name, value]),
        null, Gio.DBusCallFlags.NONE, -1, null,
        (conn, res) => {
            try {
                conn.call_finish(res);
            } catch (e) {
                console.warn(`iceland-torch: SetBrightness ${name}=${value}: ${e.message}`);
            }
            callback?.();
        });
}

// The torch state shared by the toggle, the slider and the panel icon. Writes
// are serialised (one logind call in flight, the latest target wins), so an
// older value can never land after a newer one; the sysfs read-back never
// overrides a pending target or a slider drag.
const Torch = GObject.registerClass({
    Signals: {'changed': {}},
}, class Torch extends GObject.Object {
    _init(conf) {
        super._init();
        this._conf = conf;
        this.level = conf.level;
        this.lit = false;
        this.dragging = false;
        this._target = 0;
        this._inflight = false;
        this._dirty = false;
        this._timeoutId = 0;
        this._applyId = 0;
        this.sync();
    }

    sync() {
        if (this._inflight || this._dirty || this._applyId || this.dragging)
            return;
        const lit = Math.max(...this._conf.leds.map(readBrightness));
        this.lit = lit > 0;
        this._target = lit;
        if (this.lit)
            this.level = lit;
        else
            this._clearTimeout();
        this.emit('changed');
    }

    _clearTimeout() {
        if (this._timeoutId) {
            GLib.Source.remove(this._timeoutId);
            this._timeoutId = 0;
        }
    }

    _clearApply() {
        if (this._applyId) {
            GLib.Source.remove(this._applyId);
            this._applyId = 0;
        }
    }

    _arm() {
        this._clearTimeout();
        const high = this.level >= this._conf.highLevel;
        const minutes = high ? this._conf.highAutoOffMinutes : this._conf.autoOffMinutes;
        if (minutes <= 0)
            return;
        this._timeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, minutes * 60, () => {
            this._timeoutId = 0;
            this.off();
            return GLib.SOURCE_REMOVE;
        });
    }

    _push() {
        if (this._inflight) {
            this._dirty = true;
            return;
        }
        this._inflight = true;
        const value = this._target;
        let pending = this._conf.leds.length;
        for (const name of this._conf.leds) {
            setBrightness(name, value, () => {
                if (--pending > 0)
                    return;
                this._inflight = false;
                if (this._dirty) {
                    this._dirty = false;
                    this._push();
                } else {
                    this.sync();
                }
            });
        }
    }

    on() {
        this._clearApply();
        this.lit = true;
        this._target = this.level;
        this._push();
        this._arm();
        this.emit('changed');
    }

    off() {
        this._clearTimeout();
        this._clearApply();
        this.lit = false;
        this._target = 0;
        this._push();
        this.emit('changed');
    }

    toggle() {
        if (this.lit)
            this.off();
        else
            this.on();
    }

    // From the slider: remember the level; while lit, apply it at most every APPLY_MS.
    setLevel(level) {
        this.level = Math.min(255, Math.max(1, level));
        this.emit('changed');
        if (!this.lit || this._applyId)
            return;
        this._applyId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, APPLY_MS, () => {
            this._applyId = 0;
            if (this.lit) {
                this._target = this.level;
                this._push();
                this._arm();
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    // Synchronous best effort for disable(): no callbacks, the actors go away.
    turnOff() {
        this._clearTimeout();
        this._clearApply();
        for (const name of this._conf.leds)
            setBrightness(name, 0, null);
    }
});

const TorchToggle = GObject.registerClass(
class TorchToggle extends QuickToggle {
    _init(torch) {
        super._init({title: 'Flashlight', iconName: ICON_OFF});
        this._torch = torch;
        this.connect('clicked', () => this._torch.toggle());
        this._torch.connectObject('changed', () => this._update(), this);
        this._update();
    }

    _update() {
        this.checked = this._torch.lit;
        this.iconName = this._torch.lit ? ICON_ON : ICON_OFF;
        this.subtitle = `${levelToMa(this._torch.level)} mA`;
    }
});

const TorchSlider = GObject.registerClass(
class TorchSlider extends QuickSlider {
    _init(torch) {
        super._init({iconName: ICON_ON, iconReactive: true, iconLabel: 'Turn the flashlight off'});
        this._torch = torch;
        this._updating = false;
        this.slider.accessible_name = 'Flashlight brightness';
        this.connect('icon-clicked', () => this._torch.off());
        this.slider.connect('drag-begin', () => (this._torch.dragging = true));
        this.slider.connect('drag-end', () => {
            this._torch.dragging = false;
            this._torch.setLevel(1 + Math.round(this.slider.value * 254));
        });
        this.slider.connect('notify::value', () => {
            if (!this._updating)
                this._torch.setLevel(1 + Math.round(this.slider.value * 254));
        });
        this._torch.connectObject('changed', () => this._update(), this);
        this._update();
    }

    _update() {
        this.visible = this._torch.lit;
        if (this._torch.dragging)
            return; // never fight the user's finger
        this._updating = true;
        this.slider.value = (this._torch.level - 1) / 254;
        this._updating = false;
    }
});

const TorchIndicator = GObject.registerClass(
class TorchIndicator extends SystemIndicator {
    _init(torch) {
        super._init();
        this._indicator = this._addIndicator();
        this._indicator.icon_name = ICON_ON;
        torch.connectObject('changed', () => (this._indicator.visible = torch.lit), this);
        this._indicator.visible = torch.lit;
        this.quickSettingsItems.push(new TorchToggle(torch));
    }
});

const TorchSliderIndicator = GObject.registerClass(
class TorchSliderIndicator extends SystemIndicator {
    _init(torch) {
        super._init();
        this.quickSettingsItems.push(new TorchSlider(torch));
    }
});

export default class IcelandTorchExtension extends Extension {
    enable() {
        const conf = readConf();
        conf.leds = conf.leds.filter(ledPresent);
        if (conf.leds.length === 0)
            return;
        resolveSession();
        this._torch = new Torch(conf);
        const qs = Main.panel.statusArea.quickSettings;
        this._indicator = new TorchIndicator(this._torch);
        qs.addExternalIndicator(this._indicator);
        this._sliderIndicator = new TorchSliderIndicator(this._torch);
        qs.addExternalIndicator(this._sliderIndicator, 2);
        // Something else (the sleep hook, iceland-torch) may have changed the LED: re-read on open.
        this._menuId = qs.menu.connect('open-state-changed', (menu, open) => open && this._torch?.sync());
        this._sleepId = Gio.DBus.system.signal_subscribe('org.freedesktop.login1',
            'org.freedesktop.login1.Manager', 'PrepareForSleep', '/org/freedesktop/login1',
            null, Gio.DBusSignalFlags.NONE, (conn, sender, path, iface, signal, params) => {
                const [start] = params.deepUnpack();
                if (start)
                    this._torch?.off();
                else
                    this._torch?.sync();
            });
    }

    disable() {
        // GNOME disables extensions on the lock screen: the torch goes off then.
        if (this._sleepId) {
            Gio.DBus.system.signal_unsubscribe(this._sleepId);
            this._sleepId = 0;
        }
        if (this._menuId) {
            Main.panel.statusArea.quickSettings.menu.disconnect(this._menuId);
            this._menuId = 0;
        }
        if (!this._torch)
            return;
        this._torch.turnOff();
        for (const ind of [this._indicator, this._sliderIndicator]) {
            ind.quickSettingsItems.forEach(item => item.destroy());
            ind.destroy();
        }
        this._indicator = this._sliderIndicator = null;
        this._torch = null;
    }
}
