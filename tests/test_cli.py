import unittest
from unittest.mock import patch

from freefall_omarchy.cli import _run_task, _safe_terminal_text
from freefall_omarchy.hyprland import Monitor, Window


class FakeModel:
    endpoint_is_remote = False

    def __init__(self, responses):
        self.responses = iter(responses)

    def next_action(self, history, image):
        return next(self.responses)


class FakeDesktop:
    def __init__(self):
        self.focused = []
        self.executed = []

    def focus_window(self, window):
        self.focused.append(window)

    def screenshot(self):
        return b"png", Monitor("eDP-1", 0, 0, 100, 100, 1), 100, 100

    def execute(self, action, monitor, width, height):
        self.executed.append(action)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.terminal = Window("0x1", "Terminal", "kitty")
        self.target = Window("0x2", "Browser", "firefox")

    def test_action_flow_restores_target_focus_after_approval(self):
        desktop = FakeDesktop()
        model = FakeModel(['{"action":"key","key":"ctrl+a"}', '{"action":"done"}'])
        with patch("builtins.input", return_value="y"):
            result = _run_task("Select all", model, desktop, self.terminal, self.target)
        self.assertEqual(result, 0)
        self.assertEqual(desktop.focused, [self.target, self.terminal, self.target, self.target, self.terminal])
        self.assertEqual([action.name for action in desktop.executed], ["key"])

    def test_declined_action_is_not_executed(self):
        desktop = FakeDesktop()
        model = FakeModel(['{"action":"click","x":10,"y":20}'])
        with patch("builtins.input", return_value="n"):
            result = _run_task("Click something", model, desktop, self.terminal, self.target)
        self.assertEqual(result, 0)
        self.assertEqual(desktop.executed, [])
        self.assertEqual(desktop.focused, [self.target, self.terminal])

    def test_terminal_output_escapes_control_characters(self):
        self.assertEqual(_safe_terminal_text("\x1b[31mred\n"), r"\x1b[31mred\x0a")


if __name__ == "__main__":
    unittest.main()
