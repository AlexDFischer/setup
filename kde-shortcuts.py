#!/usr/bin/python3
"""Apply the virtual desktop layout and shortcuts as the desktop user in KDE.

KWin and KGlobalAccel persist changes made through their live D-Bus APIs.
"""
# PORTABILITY: KDE Plasma/KWin + KGlobalAccel v2 D-Bus API and PyQt6.
import os
from pathlib import Path
import shutil
import sys

import dbus
from PyQt6.QtGui import QKeySequence

DESKTOP_COUNT = 9
DESKTOP_ROWS = 1
DESKTOP_MANAGER = "org.kde.KWin.VirtualDesktopManager"
DESKTOP_NUMBERS = "123456789"

# Clear the default actions that otherwise compete with these combinations.
# Directional screen moves use monitor geometry, rather than monitor numbering.
BINDINGS = {
    "Window Quick Tile Top": None,
    "Window Quick Tile Bottom": None,
    "Window to Next Screen": None,
    "Window to Previous Screen": None,
    "Window Maximize": "Meta+Up",
    "Window Minimize": "Meta+Down",
    "Window One Screen to the Left": "Meta+Shift+Left",
    "Window One Screen to the Right": "Meta+Shift+Right",
    "Window One Screen Up": "Meta+Shift+Up",
    "Window One Screen Down": "Meta+Shift+Down",
    "Window Quick Tile Left": "Meta+Left",
    "Window Quick Tile Right": "Meta+Right",
    **{f"Switch to Desktop {number}": f"Meta+{number}" for number in DESKTOP_NUMBERS},
    # Qt stores the shifted symbols produced by these number keys.
    **{
        f"Window to Desktop {number}": f"Meta+{symbol}"
        for number, symbol in zip(DESKTOP_NUMBERS, "!@#$%^&*(")
    },
}


def keys(shortcut):
    """Serialize Qt key sequences using KGlobalAccel's a(ai) D-Bus type."""
    sequences = []
    if shortcut:
        sequence = QKeySequence(shortcut)
        # KDE's QKeySequence deserializer unconditionally reads four integers.
        # Match its serializer, including zero padding for shorter sequences.
        combinations = dbus.Array(
            [sequence[i].toCombined() if i < sequence.count() else 0 for i in range(4)],
            signature="i",
        )
        sequences.append(dbus.Struct((combinations,), signature="ai"))
    return dbus.Array(sequences, signature="(ai)")


def apply_shortcuts(accel, config_home):
    # Preflight all action IDs before changing anything; KWin must be running.
    actions = accel.allActionsForComponent(dbus.Array(["kwin", "", "", ""], signature="s"))
    actions = {str(action[1]): action for action in actions}
    missing = set(BINDINGS) - actions.keys()
    if missing:
        raise RuntimeError("KWin actions unavailable: " + ", ".join(sorted(missing)))
    dolphin_actions = accel.allActionsForComponent(
        dbus.Array(["org.kde.dolphin.desktop", "", "", ""], signature="s")
    )
    launch = next((action for action in dolphin_actions if str(action[1]) == "_launch"), None)
    if launch is None:
        raise RuntimeError("Dolphin launch shortcut unavailable; install Dolphin and retry after KDE login")
    actions["Open Dolphin"] = launch
    requested_bindings = {}
    plasma_actions = accel.allActionsForComponent(
        dbus.Array(["plasmashell", "", "", ""], signature="s")
    )
    task_manager_keys = {
        f"activate task manager entry {number}": keys(f"Meta+{number}")[0]
        for number in DESKTOP_NUMBERS
    }
    for action in plasma_actions:
        action_id = str(action[1])
        if action_id in task_manager_keys:
            current = accel.shortcutKeys(action)
            conflicting = task_manager_keys[action_id]
            if conflicting in current:
                actions[action_id] = action
                requested_bindings[action_id] = dbus.Array(
                    [sequence for sequence in current if sequence != conflicting], signature="(ai)"
                )
    requested_bindings.update(
        {action: keys(shortcut) for action, shortcut in {**BINDINGS, "Open Dolphin": "Ctrl+Alt+F"}.items()}
    )
    config = config_home / "kglobalshortcutsrc"
    backup = config_home / "kglobalshortcutsrc.before-system-setup"
    if config.exists() and not backup.exists():
        shutil.copy2(config, backup)
    previous = {action: accel.shortcutKeys(actions[action]) for action in requested_bindings}
    changed = []
    try:
        for action, requested in requested_bindings.items():
            if previous[action] == requested:
                continue
            changed.append(action)
            accel.setForeignShortcutKeys(actions[action], requested)
            if accel.shortcutKeys(actions[action]) != requested:
                raise RuntimeError(f"Could not update {action}; check for shortcut conflicts")
    except Exception:
        # Avoid leaving the user with half of the requested bindings installed.
        for action in reversed(changed):
            try:
                accel.setForeignShortcutKeys(actions[action], previous[action])
            except dbus.DBusException as error:
                print(f"Could not restore {action}: {error}", file=sys.stderr)
        raise


def apply_desktop_layout(manager, properties):
    desktops = sorted(properties.Get(DESKTOP_MANAGER, "desktops"))
    for _, desktop_id, _ in reversed(desktops[DESKTOP_COUNT:]):
        manager.removeDesktop(desktop_id)
    for position in range(len(desktops), DESKTOP_COUNT):
        manager.createDesktop(dbus.UInt32(position), "")
    if properties.Get(DESKTOP_MANAGER, "rows") != DESKTOP_ROWS:
        properties.Set(DESKTOP_MANAGER, "rows", dbus.UInt32(DESKTOP_ROWS, variant_level=1))
    if (properties.Get(DESKTOP_MANAGER, "count") != DESKTOP_COUNT
            or properties.Get(DESKTOP_MANAGER, "rows") != DESKTOP_ROWS):
        raise RuntimeError("KWin did not apply the virtual desktop layout")


def main():
    if os.geteuid() == 0:
        raise RuntimeError("Run this helper as the desktop user, without sudo")
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    bus = dbus.SessionBus()
    accel = dbus.Interface(
        bus.get_object("org.kde.kglobalaccel", "/kglobalaccel"), "org.kde.KGlobalAccel"
    )
    desktop_manager = bus.get_object("org.kde.KWin", "/VirtualDesktopManager")
    manager = dbus.Interface(desktop_manager, DESKTOP_MANAGER)
    properties = dbus.Interface(desktop_manager, dbus.PROPERTIES_IFACE)
    apply_shortcuts(accel, config_home)
    apply_desktop_layout(manager, properties)
    (config_home / "autostart/setup-kde-shortcuts.desktop").unlink(missing_ok=True)
    print("KDE virtual desktops, window shortcuts and Ctrl+Alt+F for Dolphin configured.")


if __name__ == "__main__":
    try:
        main()
    except (dbus.DBusException, RuntimeError, OSError) as error:
        print(f"KDE shortcut setup: {error}", file=sys.stderr)
        sys.exit(1)
