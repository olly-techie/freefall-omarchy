import json
import struct
import unittest
from subprocess import CompletedProcess

from freefall_omarchy.actions import Action
from freefall_omarchy.hyprland import DesktopError, HyprlandDesktop, Monitor, Window


class HyprlandTests(unittest.TestCase):
    def test_maps_screenshot_pixels_to_scaled_monitor_layout(self):
        monitor = Monitor("DP-1", 1920, 0, 2560, 1440, 1.5)
        self.assertEqual(monitor.to_layout(1500, 900, 2560, 1440), (2920, 600))
        with self.assertRaises(DesktopError):
            monitor.to_layout(2560, 0, 2560, 1440)

    def test_captures_focused_monitor_only(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1920, 1080) + b"payload"
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            if command[:3] == ["hyprctl", "-j", "monitors"]:
                return CompletedProcess(command, 0, stdout=json.dumps([{
                    "name": "eDP-1", "x": 0, "y": 0, "width": 1920, "height": 1080,
                    "scale": 1.0, "focused": True,
                }]))
            return CompletedProcess(command, 0, stdout=png)

        image, monitor, width, height = HyprlandDesktop(fake_run).screenshot()
        self.assertEqual((image, monitor.name, width, height), (png, "eDP-1", 1920, 1080))
        self.assertEqual(calls[-1], ["grim", "-o", "eDP-1", "-"])

    def test_click_executes_only_argument_arrays(self):
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            if command == ["hyprctl", "cursorpos"]:
                return CompletedProcess(command, 0, stdout="20, 30")
            return CompletedProcess(command, 0, stdout="")

        desktop = HyprlandDesktop(fake_run)
        desktop.execute(Action("click", {"x": 20, "y": 30}), Monitor("eDP-1", 0, 0, 100, 100, 1), 100, 100)
        self.assertEqual(calls, [
            ["hyprctl", "dispatch", "movecursor", "20", "30"],
            ["hyprctl", "cursorpos"],
            ["ydotool", "click", "0xC0"],
        ])

    def test_click_is_not_sent_if_pointer_position_cannot_be_verified(self):
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            if command == ["hyprctl", "cursorpos"]:
                return CompletedProcess(command, 0, stdout="90, 90")
            return CompletedProcess(command, 0, stdout="")

        desktop = HyprlandDesktop(fake_run)
        with self.assertRaises(DesktopError):
            desktop.execute(
                Action("click", {"x": 20, "y": 30}),
                Monitor("eDP-1", 0, 0, 100, 100, 1),
                100,
                100,
            )
        self.assertNotIn(["ydotool", "click", "0xC0"], calls)

    def test_focus_is_verified_before_input(self):
        target = Window("0x2", "Browser", "firefox")

        def fake_run(command, **kwargs):
            if command == ["hyprctl", "-j", "activewindow"]:
                return CompletedProcess(command, 0, stdout=json.dumps({
                    "address": "0x2", "title": "Browser", "class": "firefox",
                }))
            return CompletedProcess(command, 0, stdout="")

        HyprlandDesktop(fake_run).focus_window(target)

        def wrong_focus(command, **kwargs):
            if command == ["hyprctl", "-j", "activewindow"]:
                return CompletedProcess(command, 0, stdout=json.dumps({
                    "address": "0x1", "title": "Terminal", "class": "kitty",
                }))
            return CompletedProcess(command, 0, stdout="")

        with self.assertRaises(DesktopError):
            HyprlandDesktop(wrong_focus).focus_window(target)


if __name__ == "__main__":
    unittest.main()
