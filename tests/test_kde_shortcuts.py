"""Run with /usr/bin/python3 -m unittest discover -s tests."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("shortcuts", Path(__file__).resolve().parents[1] / "kde-shortcuts.py")
shortcuts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shortcuts)


class FakeAccel:
    def __init__(self):
        self.values = {}
        self.missing = None
        self.conflict = None
        self.calls = []

    def allActionsForComponent(self, component):
        if component[0] == "org.kde.dolphin.desktop":
            return [] if self.missing == "Dolphin" else [[component[0], "_launch", "Dolphin", "Open Dolphin"]]
        if component[0] == "plasmashell":
            return [["plasmashell", "activate task manager entry 1", "Plasma", "Activate Task Manager Entry 1"]]
        return [["kwin", action, "KWin", action] for action in shortcuts.BINDINGS if action != self.missing]

    def setForeignShortcutKeys(self, action, keys):
        self.calls.append(action[1])
        self.values[action[1]] = [] if action[1] == self.conflict and keys == shortcuts.keys('Meta+Down') else keys

    def shortcutKeys(self, action):
        return self.values.get(action[1], [])


class FakeDesktopManager:
    def __init__(self, count):
        self.desktops = [(position, f"id-{position}", "Custom name") for position in range(count)]
        self.rows = 2

    def Get(self, interface, name):
        return {"desktops": self.desktops, "count": len(self.desktops), "rows": self.rows}[name]

    def Set(self, interface, name, value):
        self.rows = value

    def createDesktop(self, position, name):
        self.desktops.insert(position, (position, f"new-{position}", name))

    def removeDesktop(self, desktop_id):
        self.desktops = [desktop for desktop in self.desktops if desktop[1] != desktop_id]


class ShortcutTests(unittest.TestCase):
    def test_key_sequences_match_kde_wire_format(self):
        self.assertEqual(shortcuts.keys(None), [])
        single = shortcuts.keys('Meta+Up')
        self.assertEqual(single.signature, '(ai)')
        self.assertEqual(single[0].signature, 'ai')
        self.assertEqual(single[0][0].signature, 'i')
        self.assertEqual(list(single[0][0]), [0x10000000 | 0x01000013, 0, 0, 0])
        multi = shortcuts.keys('Ctrl+K, Ctrl+C')
        self.assertEqual(list(multi[0][0]), [0x04000000 | ord('K'), 0x04000000 | ord('C'), 0, 0])

    def test_keys_and_conflicting_defaults(self):
        accel = FakeAccel()
        accel.values["Window Quick Tile Top"] = shortcuts.keys("Meta+Up")
        task_entry = "activate task manager entry 1"
        accel.values[task_entry] = shortcuts.keys("Meta+1") + shortcuts.keys("Meta+F1")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / "kglobalshortcutsrc"
            config.write_text("original shortcuts")
            shortcuts.apply_shortcuts(accel, home)
            shortcuts.apply_shortcuts(accel, home)
            self.assertEqual(config.read_text(), "original shortcuts")
            self.assertEqual((home / "kglobalshortcutsrc.before-system-setup").read_text(), "original shortcuts")
        self.assertEqual(accel.values["_launch"], shortcuts.keys("Ctrl+Alt+F"))
        self.assertNotIn("next activity", accel.values)
        self.assertNotIn("previous activity", accel.values)
        self.assertEqual(int(accel.values["Window Minimize"][0][0][0]), 0x10000000 | 0x01000015)
        self.assertEqual(int(accel.values["Window One Screen to the Left"][0][0][0]), 0x10000000 | 0x02000000 | 0x01000012)
        for action in ["Window Quick Tile Top", "Window Quick Tile Bottom", "Window to Next Screen", "Window to Previous Screen"]:
            self.assertEqual(accel.values.get(action, []), [])
        self.assertLess(accel.calls.index("Window Quick Tile Top"), accel.calls.index("Window Maximize"))
        self.assertLess(accel.calls.index(task_entry), accel.calls.index("Switch to Desktop 1"))
        self.assertEqual(accel.values[task_entry], shortcuts.keys("Meta+F1"))
        self.assertEqual(accel.values["Switch to Desktop 9"], shortcuts.keys("Meta+9"))
        self.assertEqual(accel.values["Window to Desktop 5"], shortcuts.keys("Meta+%"))

    def test_missing_actions_prevent_changes(self):
        accel = FakeAccel()
        accel.missing = "Window Minimize"
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "unavailable"):
            shortcuts.apply_shortcuts(accel, Path(tmp))
        self.assertEqual(accel.calls, [])

    def test_missing_dolphin_prevents_partial_changes(self):
        accel = FakeAccel()
        accel.missing = "Dolphin"
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "Dolphin"):
            shortcuts.apply_shortcuts(accel, Path(tmp))
        self.assertEqual(accel.calls, [])

    def test_conflict_is_reported(self):
        accel = FakeAccel()
        accel.conflict = "Window Minimize"
        accel.values['Window Maximize'] = shortcuts.keys('Meta+F10')
        accel.values['Window Minimize'] = shortcuts.keys('Meta+PgDown')
        previous = dict(accel.values)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "conflicts"):
            shortcuts.apply_shortcuts(accel, Path(tmp))
        for action, keys in previous.items():
            self.assertEqual(accel.values[action], keys)


class DesktopLayoutTests(unittest.TestCase):
    def test_resizes_layout_and_preserves_existing_desktops(self):
        for initial_count in (1, 5, 9, 11):
            with self.subTest(initial_count=initial_count):
                manager = FakeDesktopManager(initial_count)
                existing = manager.desktops[:9]
                shortcuts.apply_desktop_layout(manager, manager)
                self.assertEqual(manager.rows, 1)
                self.assertEqual(len(manager.desktops), 9)
                self.assertEqual(manager.desktops[:len(existing)], existing)
                configured = manager.desktops.copy()
                shortcuts.apply_desktop_layout(manager, manager)
                self.assertEqual(manager.desktops, configured)


if __name__ == "__main__":
    unittest.main()
