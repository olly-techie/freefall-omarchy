# Freefall Omarchy

An early Linux/Omarchy edition of [Freefall](https://github.com/olly-techie/freefall), built as a terminal-first desktop agent for Hyprland. It takes a screenshot of the focused monitor, asks a vision-capable OpenAI-compatible model for one action, and asks you to approve that action before it is sent to the desktop.

This is an experimental MVP, not feature parity with the macOS app. The UI is CLI-only; it does not yet read the accessibility tree, handle voice, or provide a tray icon/overlay. Start Freefall from a terminal while the target app is open. It lists other Hyprland windows, switches focus to the selected app for screenshots/actions, then switches back to the terminal for each approval.

## Requirements

- Omarchy or another Hyprland Wayland session
- Python 3.11+
- `hyprctl`, `grim`, `ydotool` (with its daemon running), and `wtype`
- A vision-capable OpenAI-compatible model endpoint

On Omarchy, install the system tools with `omarchy pkg add grim`, `omarchy pkg add ydotool`, and `omarchy pkg add wtype`. Start and configure `ydotoold` according to your distribution before using actions; it needs access to `/dev/uinput`. Do not run Freefall as root.

## Run from a checkout

```sh
git clone https://github.com/olly-techie/freefall-omarchy.git
cd freefall-omarchy
python -m venv .venv
. .venv/bin/activate
pip install -e .

export OPENAI_API_KEY="your-key"
export FREEFALL_MODEL="gpt-4o-mini"
freefall-omarchy
```

For a compatible local endpoint, set `OPENAI_BASE_URL` (for example `http://127.0.0.1:11434/v1`) and `FREEFALL_MODEL`. Remote endpoints must use HTTPS. The client sends screenshots to the configured endpoint; it asks before starting a task when that endpoint is remote. API keys are read from the environment and are never saved by Freefall.

Run `freefall-omarchy --check` to inspect the desktop dependencies and model configuration without capturing a screen or making a network request.

## Safety and limitations

- Each click, keystroke, text entry, and scroll requires an explicit `y` approval in the terminal. Declining stops the task. Approval is not inferred from on-screen content.
- There is no shell-command action. The model cannot invoke programs through the action protocol.
- Screenshots may contain private information. Remote model providers receive the screenshot when you approve a remote task.
- Control uses `ydotool`'s virtual input device. Its system-level access is powerful; install and configure it only if you understand that tradeoff.
- Only the focused Hyprland monitor is captured. Multiple-monitor layouts and fractional scaling should be validated on the target machine before relying on coordinate actions.
- Do not use this MVP for unattended actions or safety-critical workflows.

## Development

```sh
python -m unittest discover -s tests -v
```

The tests use mocks and do not capture the desktop, send network requests, or require Omarchy.
See [the Omarchy completion plan](docs/OMARCHY_COMPLETION_PLAN.md) for the implementation sequence,
acceptance criteria, and handoff notes.
