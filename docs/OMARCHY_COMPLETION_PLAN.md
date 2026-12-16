# Freefall Omarchy completion plan

This document is the handoff plan for taking the current terminal MVP to a dependable,
installable Omarchy application. Work the milestones in order unless a dependency or
acceptance test shows they need to be rearranged. Keep this plan current as milestones land.

## Goal and scope

Deliver an Omarchy-first desktop agent that can be installed and launched without opening a
development terminal, accept a text task, observe a selected application, and execute reviewed
mouse/keyboard actions. It must remain honest about Wayland limitations: if the compositor or
target app does not permit an operation, report that capability as unavailable instead of
silently switching to a weaker or broader control method.

The first complete release does not need macOS feature parity. Voice, broad provider parity,
and support for non-Hyprland desktops can follow after the basic Omarchy workflow is reliable.

## Handoff snapshot

The repo currently contains a Python 3.11+ CLI package with no runtime Python dependencies:

- `src/freefall_omarchy/actions.py` validates a small JSON action vocabulary. It intentionally
  has no shell or arbitrary command action.
- `src/freefall_omarchy/model.py` sends the current screenshot and short conversation history
  to an OpenAI-compatible chat-completions endpoint. Remote endpoints require HTTPS and an API
  key; a remote screenshot opt-in is requested by the CLI.
- `src/freefall_omarchy/hyprland.py` reads Hyprland windows/monitors, captures the focused
  monitor with `grim`, maps screenshot coordinates, and controls input with `hyprctl`,
  `ydotool`, and `wtype`. It verifies focused-window and pointer changes before acting.
- `src/freefall_omarchy/cli.py` selects a target window, alternates focus between it and the
  terminal for each approval, and stops after 40 model actions.
- `tests/` contains mocked unit tests. `.github/workflows/ci.yml` runs them on Ubuntu.

Start a handoff by checking the worktree and running:

```sh
python -m unittest discover -s tests -v
python -m compileall -q src tests
python -m pip install -e .
freefall-omarchy --help
```

The development environment that produced this plan did not have a live Hyprland/Omarchy
session or the desktop commands installed. The mocked tests are not evidence that input,
focus restoration, output scaling, or `ydotoold` work on a real Omarchy machine. Make the
first real-session milestone explicit; do not describe the MVP as Omarchy-verified until it
passes there.

## Invariants for all follow-on work

1. **Fail closed.** Validate model output and target state immediately before input. On focus,
   coordinate, permission, or backend errors, send no action and tell the user why.
2. **No arbitrary execution.** Do not add a shell, terminal, script, or general process-launch
   action to the model protocol. App launch, if added, must be a separate, narrowly validated
   action with user-visible approval.
3. **Keep review explicit.** Retain per-action approval until an independently tested risk
   gate exists. A model-provided `confirm` is not a substitute for application-side controls.
4. **Protect secrets and screenshots.** Never persist API keys in settings files or logs.
   Never send screenshots to a remote endpoint without an explicit user opt-in for that run.
5. **Respect compositor policy.** Prefer compositor/accessibility-mediated actions. Treat
   `/dev/uinput` access as privileged; never run the app as root or silently enable a system
   service/group permission.
6. **Keep the CLI usable.** Preserve the current CLI as a diagnostic and fallback interface
   after adding a desktop UI.

## Ordered milestones

### 1. Verify and harden the real Hyprland backend — blocking

- On a clean Omarchy session, record Omarchy/Hyprland versions and verify `hyprctl`, `grim`,
  `ydotoold`, `ydotool`, and `wtype` behavior and setup requirements.
- Exercise target-window selection and focus restoration across same- and different-workspace
  windows. Confirm that a failed focus check prevents keyboard and pointer input.
- Test `grim` dimensions and coordinate conversion at scale 1.0 and fractional scale, plus
  monitor offsets. Test the actual `hyprctl cursorpos` output format and `ydotool` wheel
  direction/amount. Fix discrepancies rather than weakening checks.
- Verify that text and key chords reach the selected app (not the approval terminal); check
  Unicode, modifiers, cancellation, and missing/unauthorized `ydotoold` cases.
- Add reproducible integration tests using a harmless test window where feasible. Keep the
  existing mocks for fast CI.

**Accept when:** a human can run a short, harmless task in Omarchy; declined actions do not run;
approved actions go only to the selected window; unsupported control fails with a clear error.
Document the exact system setup and limitations.

### 2. Add accessibility-backed observations — blocking for dependable control

- Add an AT-SPI2/D-Bus observer behind a small interface, keeping `HyprlandDesktop` as the
  compositor/screenshot/input adapter rather than mixing tree traversal into the agent loop.
- Identify controls by role, accessible name, value/state where safe, and bounds. Do not read
  secure/password values. Bound traversal time and element count; treat an unavailable or hung
  accessibility bus as a partial observation, not a process hang.
- Let the model use stable observation IDs for controls and use screenshot coordinates only
  when the tree is absent or insufficient. Re-resolve the element and confirm its target/window
  immediately before acting.
- Add fixtures/mocks for empty trees, inaccessible apps, stale element IDs, secure fields,
  large trees, and timeout behavior.

**Accept when:** common GTK, browser, and Qt apps provide useful semantic controls; inaccessible
apps still produce a screenshot-only observation with an explicit capability note.

### 3. Separate the agent loop from the CLI

- Introduce typed protocols for perception, execution, model sessions, and UI notifications.
  Keep the action parser and policy logic independent of GTK and Hyprland.
- Add cancellation, bounded retries for malformed model responses, request timeouts, and
  predictable task/turn limits. Keep conversation history bounded and avoid retaining old
  screenshots unnecessarily.
- Replace direct terminal focus as the only approval surface with an application UI. Recommended
  first UI: a small GTK4/libadwaita command panel with task entry, target selection, progress,
  explicit confirm/decline, stop, and error states. The target app must remain correctly focused
  when an action is executed. Keep CLI approval as a supported fallback.
- Make unsupported actions and capability loss visible in the UI; do not report success when
  the compositor dropped an event.

**Accept when:** the same agent-loop tests run against fake and desktop adapters, and the user
can start, steer/stop, approve, decline, and recover from errors without relying on a terminal
window being focused.

### 4. Strengthen settings, provider, and permission handling

- Keep the OpenAI-compatible endpoint as the first supported provider. Add provider presets or
  additional APIs only with request/stream/error tests and documented vision requirements.
- Store keys through Secret Service/libsecret when a settings UI is added; retain environment
  variables as a development/automation override. Do not expose keys in diagnostics or errors.
- Make local versus remote endpoint, model, screenshot-sharing choice, and connection status
  visible before a task. Support local endpoints without requiring a key.
- Decide and document the supported screenshot permission/capture path for Omarchy. If a portal
  backend is used, request permission through it and handle revocation/session restart.

**Accept when:** provider setup and a connection test work without logging secrets; remote
screen sharing has an explicit per-run consent path; local-model use is documented and tested.

### 5. Finish desktop integration and packaging

- Add a `.desktop` launcher and an Arch package (`PKGBUILD`/AUR-ready) with runtime dependencies,
  versioning, and uninstall behavior. Do not silently configure privileged input access.
- Integrate with Omarchy through user-owned configuration or documented keybinding instructions;
  never edit Omarchy-managed files in `/usr/share/omarchy`.
- Decide whether a tray/status item is supported by the target panel. Keep a normal app window
  and keyboard launch path if a tray item is unavailable.
- Add an Arch/Omarchy CI or package-build check in addition to Ubuntu unit tests. Build in a
  clean environment and verify the installed executable and desktop entry.
- Document install, model configuration, input-device setup, removal, known limitations, and
  troubleshooting in `README.md`.

**Accept when:** a fresh Omarchy user can install, launch, configure, run a harmless task, and
uninstall using only the documented steps.

### 6. Release readiness

- Run the full unit suite and package checks; review all changed files for secrets and unsafe
  process execution.
- Complete the live Omarchy acceptance run: launch app, select target, screenshot, accessible
  click, text entry, key chord, scroll, decline, stop, remote consent, local endpoint, and
  failure recovery. Include scale 1.0 and one fractional-scale display if available.
- Verify no action occurs after target focus changes, the target window closes, confirmation is
  declined, the user stops a task, or any required backend fails.
- Update version/changelog and publish a tagged release only after the clean-install test.

**Release definition:** all blocking milestones above pass; no known silent-action or secret
handling issue remains; install and removal work on a supported Omarchy release; limitations
are documented; CI and the manual acceptance checklist are green.

## Suggested immediate next task

Complete Milestone 1 on an actual Omarchy machine before expanding features. The current CLI
depends on focus switching and virtual input, and neither can be proven by the existing mock
tests. Record results in the tests/docs, fix the backend or change it to a compositor-supported
approach, then continue to AT-SPI observations.
