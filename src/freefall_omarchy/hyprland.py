"""Hyprland screenshots and explicit desktop input actions."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
from dataclasses import dataclass
from typing import Callable

from .actions import Action


class DesktopError(RuntimeError):
    """A user-facing error from the desktop backend."""


@dataclass(frozen=True)
class Monitor:
    name: str
    x: int
    y: int
    width: int
    height: int
    scale: float

    @classmethod
    def from_json(cls, value: dict[str, object]) -> "Monitor":
        try:
            name = value["name"]
            x, y = value["x"], value["y"]
            width, height = value["width"], value["height"]
            scale = value["scale"]
        except KeyError as error:
            raise DesktopError("Hyprland returned incomplete monitor information.") from error
        if (
            not isinstance(name, str)
            or not isinstance(x, int)
            or isinstance(x, bool)
            or not isinstance(y, int)
            or isinstance(y, bool)
            or not isinstance(width, int)
            or isinstance(width, bool)
            or not isinstance(height, int)
            or isinstance(height, bool)
            or not isinstance(scale, (int, float))
            or isinstance(scale, bool)
            or not math.isfinite(scale)
            or scale <= 0
            or width <= 0
            or height <= 0
        ):
            raise DesktopError("Hyprland returned invalid monitor information.")
        return cls(name, x, y, width, height, float(scale))

    def to_layout(self, pixel_x: int, pixel_y: int, image_width: int, image_height: int) -> tuple[int, int]:
        if not 0 <= pixel_x < image_width or not 0 <= pixel_y < image_height:
            raise DesktopError("The requested point is outside the screenshot.")
        if image_width != self.width or image_height != self.height:
            raise DesktopError("Screenshot dimensions do not match the focused monitor.")
        return round(self.x + pixel_x / self.scale), round(self.y + pixel_y / self.scale)


@dataclass(frozen=True)
class Window:
    address: str
    title: str
    app_class: str


class HyprlandDesktop:
    def __init__(self, run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> None:
        self.run = run

    @staticmethod
    def missing_commands() -> list[str]:
        return [name for name in ("hyprctl", "grim", "ydotool", "wtype") if shutil.which(name) is None]

    def focused_monitor(self) -> Monitor:
        result = self._run(["hyprctl", "-j", "monitors"], capture_output=True, text=True)
        try:
            monitors = json.loads(result.stdout)
            if not isinstance(monitors, list) or not all(isinstance(monitor, dict) for monitor in monitors):
                raise DesktopError("Hyprland returned an invalid monitor list.")
            focused = next((monitor for monitor in monitors if monitor.get("focused")), None)
            if focused is None:
                raise DesktopError("No focused Hyprland monitor was found.")
            return Monitor.from_json(focused)
        except (json.JSONDecodeError, TypeError):
            raise DesktopError("Could not read Hyprland monitor information.") from None

    def active_window(self) -> Window:
        result = self._run(["hyprctl", "-j", "activewindow"], capture_output=True, text=True)
        try:
            window = json.loads(result.stdout)
            return self._window_from_json(window)
        except (json.JSONDecodeError, TypeError):
            raise DesktopError("Could not identify the active terminal window.") from None

    def windows(self) -> list[Window]:
        result = self._run(["hyprctl", "-j", "clients"], capture_output=True, text=True)
        try:
            values = json.loads(result.stdout)
            if not isinstance(values, list):
                raise DesktopError("Hyprland returned an invalid window list.")
            return [self._window_from_json(value) for value in values]
        except (json.JSONDecodeError, TypeError):
            raise DesktopError("Could not read the Hyprland window list.") from None

    def focus_window(self, window: Window) -> None:
        self._run(
            ["hyprctl", "dispatch", "focuswindow", f"address:{window.address}"],
            capture_output=True,
            text=True,
        )
        focused = self.active_window()
        if focused.address.lower() != window.address.lower():
            raise DesktopError(f"Hyprland did not focus the requested window: {window.title}.")

    def screenshot(self) -> tuple[bytes, Monitor, int, int]:
        monitor = self.focused_monitor()
        result = self._run(["grim", "-o", monitor.name, "-"], capture_output=True)
        image = result.stdout
        if not isinstance(image, bytes) or len(image) < 24 or image[:8] != b"\x89PNG\r\n\x1a\n":
            raise DesktopError("grim did not return a valid PNG screenshot.")
        width, height = struct.unpack(">II", image[16:24])
        if width != monitor.width or height != monitor.height:
            raise DesktopError(
                "The focused-monitor screenshot dimensions differ from Hyprland's monitor data; "
                "coordinate control is disabled for this display."
            )
        return image, monitor, width, height

    def execute(self, action: Action, monitor: Monitor, image_width: int, image_height: int) -> None:
        args = action.arguments
        if action.name == "click":
            x, y = monitor.to_layout(args["x"], args["y"], image_width, image_height)
            self._move_cursor(x, y)
            self._run(["ydotool", "click", "0xC0"], capture_output=True, text=True)
        elif action.name == "type":
            self._run(["wtype", "-"], input=args["text"], capture_output=True, text=True)
        elif action.name == "key":
            self._press_key(args["key"])
        elif action.name == "scroll":
            if "x" in args:
                x, y = monitor.to_layout(args["x"], args["y"], image_width, image_height)
                self._move_cursor(x, y)
            delta = args["amount"] if args["direction"] == "up" else -args["amount"]
            self._run(
                ["ydotool", "mousemove", "--wheel", "--ypos", str(delta)],
                capture_output=True,
                text=True,
            )
        else:
            raise DesktopError(f"Cannot execute action {action.name!r}.")

    def _press_key(self, chord: str) -> None:
        parts = chord.lower().split("+")
        if len(parts) > 4 or any(not part for part in parts):
            raise DesktopError("Use a simple key name or a key chord such as ctrl+a.")
        modifiers = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "super": "logo"}
        key_names = {
            "enter": "Return",
            "return": "Return",
            "tab": "Tab",
            "esc": "Escape",
            "escape": "Escape",
            "space": "space",
            "backspace": "BackSpace",
            "delete": "Delete",
            "home": "Home",
            "end": "End",
            "up": "Up",
            "down": "Down",
            "left": "Left",
            "right": "Right",
            "pageup": "Page_Up",
            "pagedown": "Page_Down",
        }
        key = parts[-1]
        if key not in key_names and not (len(key) == 1 and key.isascii() and key.isalnum()):
            raise DesktopError(f"Unsupported key name: {key!r}.")
        command: list[str] = []
        for modifier in parts[:-1]:
            if modifier not in modifiers:
                raise DesktopError(f"Unsupported modifier: {modifier!r}.")
            command.extend(["-M", modifiers[modifier]])
        command.extend(["-k", key_names.get(key, key)])
        for modifier in reversed(parts[:-1]):
            command.extend(["-m", modifiers[modifier]])
        self._run(["wtype", *command], capture_output=True, text=True)

    def _move_cursor(self, x: int, y: int) -> None:
        self._run(["hyprctl", "dispatch", "movecursor", str(x), str(y)], capture_output=True, text=True)
        result = self._run(["hyprctl", "cursorpos"], capture_output=True, text=True)
        try:
            actual_x, actual_y = (int(value.strip()) for value in result.stdout.split(",", maxsplit=1))
        except (AttributeError, TypeError, ValueError):
            raise DesktopError("Could not verify the pointer position; click was not sent.") from None
        if abs(actual_x - x) > 1 or abs(actual_y - y) > 1:
            raise DesktopError("Hyprland did not move the pointer to the requested point; click was not sent.")

    @staticmethod
    def _window_from_json(value: dict[str, object]) -> Window:
        if not isinstance(value, dict):
            raise DesktopError("Hyprland returned invalid window information.")
        address = value.get("address")
        title = value.get("title")
        app_class = value.get("class")
        if not isinstance(address, str) or not address.startswith("0x") or len(address) <= 2:
            raise DesktopError("Hyprland returned a window without a valid address.")
        if not all(character in "0123456789abcdefABCDEF" for character in address[2:]):
            raise DesktopError("Hyprland returned an invalid window address.")
        return Window(
            address=address,
            title=title if isinstance(title, str) else "(untitled)",
            app_class=app_class if isinstance(app_class, str) else "(unknown app)",
        )

    def _run(self, command: list[str], **kwargs) -> subprocess.CompletedProcess:
        try:
            result = self.run(command, check=False, timeout=10, **kwargs)
        except FileNotFoundError as error:
            raise DesktopError(f"Required desktop command is unavailable: {command[0]}.") from error
        except subprocess.TimeoutExpired as error:
            raise DesktopError(f"Desktop command timed out: {command[0]}.") from error
        except OSError as error:
            raise DesktopError(f"Could not run desktop command {command[0]}: {error.strerror or 'system error'}.") from error
        if result.returncode:
            detail = (getattr(result, "stderr", "") or "").strip()
            if isinstance(detail, bytes):
                detail = detail.decode("utf-8", errors="replace")
            detail = "".join(character for character in detail if character.isprintable() or character == " ")
            message = detail[:240] if detail else f"exit status {result.returncode}"
            raise DesktopError(f"{command[0]} failed: {message}")
        return result
