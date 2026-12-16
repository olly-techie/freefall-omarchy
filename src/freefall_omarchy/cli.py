"""Interactive, action-by-action CLI for an Omarchy desktop session."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .actions import Action, ActionError, parse_action
from .hyprland import DesktopError, HyprlandDesktop, Monitor, Window
from .model import ModelClient, ModelError

MAX_ACTIONS = 40


def main() -> int:
    parser = argparse.ArgumentParser(description="Review and approve Freefall desktop actions.")
    parser.add_argument("task", nargs="?", help="What you want Freefall to do")
    parser.add_argument("--check", action="store_true", help="Check configuration without capturing a screenshot")
    parser.add_argument("--version", action="version", version=f"Freefall Omarchy {__version__}")
    args = parser.parse_args()

    desktop = HyprlandDesktop()
    try:
        client = ModelClient()
    except ModelError as error:
        if not args.check:
            print(f"Configuration error: {error}", file=sys.stderr)
            return 2
        client = None

    missing = desktop.missing_commands()
    if missing:
        print(f"Missing desktop commands: {', '.join(missing)}")
    elif not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        print("No active Hyprland session detected (HYPRLAND_INSTANCE_SIGNATURE is unset).")
    else:
        print("Hyprland commands are available.")

    if client:
        print(f"Model: {_safe_terminal_text(client.model)} ({'remote' if client.endpoint_is_remote else 'local'} endpoint)")
    elif not args.check:
        print("Model configuration is invalid.", file=sys.stderr)
        return 2
    if args.check:
        return 1 if missing or not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or client is None else 0
    if missing:
        return 2
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return 2

    task = args.task or input("What would you like Freefall to do? ").strip()
    if not task:
        print("No task provided.", file=sys.stderr)
        return 2
    assert client is not None
    if client.endpoint_is_remote:
        print(f"A screenshot of your focused monitor will be sent to {_safe_terminal_text(client.base_url)}.")
        if not _yes_no("Start and share screenshots with this provider?"):
            print("Cancelled.")
            return 0

    try:
        terminal = desktop.active_window()
        targets = [window for window in desktop.windows() if window.address != terminal.address]
    except DesktopError as error:
        print(f"Could not prepare desktop control: {error}", file=sys.stderr)
        return 2
    target = _choose_target(targets)
    if target is None:
        print("No target window selected.")
        return 0
    return _run_task(task, client, desktop, terminal, target)


def _choose_target(targets: list[Window]) -> Window | None:
    if not targets:
        print("Open the app you want to control before starting Freefall.")
        return None
    print("Choose the app to control:")
    for index, window in enumerate(targets, 1):
        print(f"  {index}. {_safe_terminal_text(window.title)} — {_safe_terminal_text(window.app_class)}")
    try:
        selected = input("Window number (blank to cancel): ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not selected:
        return None
    try:
        index = int(selected)
    except ValueError:
        print("Enter one of the listed numbers.", file=sys.stderr)
        return None
    if not 1 <= index <= len(targets):
        print("Enter one of the listed numbers.", file=sys.stderr)
        return None
    return targets[index - 1]


def _run_task(
    task: str,
    client: ModelClient,
    desktop: HyprlandDesktop,
    terminal: Window,
    target: Window,
) -> int:
    history: list[dict[str, object]] = []
    last_feedback = "This is the first observation."
    for step in range(1, MAX_ACTIONS + 1):
        try:
            desktop.focus_window(target)
            image, monitor, width, height = desktop.screenshot()
            prompt = (
                f"User task: {task}\n"
                f"Target window: {target.title} ({target.app_class}).\n"
                f"Observation {step}/{MAX_ACTIONS}; screenshot is {width}x{height} pixels. "
                f"{last_feedback}\nChoose the next single action."
            )
            history.append({"role": "user", "content": prompt})
            content = client.next_action(history, image)
            history.append({"role": "assistant", "content": content})
            history = history[-10:]
            action = parse_action(content)
            if action.name == "done":
                _restore_terminal(desktop, terminal)
                print("Task finished.")
                return 0
            if action.name == "say":
                desktop.focus_window(terminal)
                print(f"Freefall: {_safe_terminal_text(action.arguments['message'])}")
                last_feedback = "The status message was shown. Continue or finish."
                continue
            if action.name == "confirm":
                desktop.focus_window(terminal)
                approved = _yes_no(f"Model asks: {_safe_terminal_text(action.arguments['message'])}")
                last_feedback = "The user approved continuing." if approved else "The user declined. Stop this task."
                if not approved:
                    return 0
                continue
            if action.name == "look":
                last_feedback = "A new screenshot was requested."
                continue
            desktop.focus_window(terminal)
            if not _approve_action(action, monitor):
                print("Task stopped; action was not sent.")
                return 0
            desktop.focus_window(target)
            desktop.execute(action, monitor, width, height)
            last_feedback = "The reviewed action was sent. Inspect the new screen before acting again."
        except (ActionError, DesktopError, ModelError) as error:
            _restore_terminal(desktop, terminal)
            print(f"Task stopped: {error}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            _restore_terminal(desktop, terminal)
            print("\nStopped.")
            return 130
    _restore_terminal(desktop, terminal)
    print(f"Task stopped at the {MAX_ACTIONS}-action limit.")
    return 1


def _restore_terminal(desktop: HyprlandDesktop, terminal: Window) -> None:
    try:
        desktop.focus_window(terminal)
    except DesktopError as error:
        print(f"Could not restore the Freefall terminal: {error}", file=sys.stderr)


def _approve_action(action: Action, monitor: Monitor) -> bool:
    if action.name == "click":
        summary = (
            f"Click screenshot point ({action.arguments['x']}, {action.arguments['y']}) "
            f"on {_safe_terminal_text(monitor.name)}"
        )
    elif action.name == "type":
        text = action.arguments["text"].replace("\n", "\\n")
        summary = f"Type {text!r}"
    elif action.name == "key":
        summary = f"Press {action.arguments['key']}"
    elif action.name == "scroll":
        summary = f"Scroll {action.arguments['direction']} {action.arguments['amount']} step(s)"
    else:
        return False
    return _yes_no(summary)


def _yes_no(prompt: str) -> bool:
    try:
        answer = input(f"{prompt} [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer == "y"


def _safe_terminal_text(text: str) -> str:
    """Escape control characters so model- or app-supplied text cannot alter the terminal."""
    return "".join(
        character
        if character.isprintable()
        else f"\\x{ord(character):02x}" if ord(character) <= 0xFF
        else f"\\u{ord(character):04x}" if ord(character) <= 0xFFFF
        else f"\\U{ord(character):08x}"
        for character in text
    )
