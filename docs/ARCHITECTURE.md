# Architecture

## Overview

LuminaSync watches the foreground window on Windows. When the executable matches a configured profile, it applies color settings; otherwise it applies the desktop profile (or restores baseline if the observer is off).

```
┌─────────────┐     poll 1s      ┌──────────────────┐
│ window_     │ ───────────────► │ LuminaEngine     │
│ monitor     │   foreground exe │ state machine    │
└─────────────┘                  └────────┬─────────┘
                                          │
                    ┌─────────────────────┼─────────────────────┐
                    ▼                     ▼                     ▼
            ┌──────────────┐      ┌──────────────┐      ┌──────────────┐
            │ ProfileMgr   │      │ DisplayMgr   │      │ GUI (optional)│
            │ profiles.json│      │ GDI + NVAPI  │      │ edits profiles│
            └──────────────┘      └──────────────┘      └──────────────┘
```

## Components

### `LuminaEngine`

- Daemon thread, default interval 1.0s.
- Calls display APIs **only** when `get_foreground_executable()` changes.
- States: `desktop` | `profile`.

### `WindowsDisplayManager`

- On init: opens NVAPI session (if available), captures `DesktopBaseline` (gamma ramp + DVC + hue).
- `apply_profile(ColorProfile)` — LUT via GDI; vibrance/hue via NVAPI.
- `restore_defaults()` — baseline values.
- `shutdown()` — restore then close NVAPI.

### `ProfileManager`

- Path: `%APPDATA%/LuminaSync/profiles.json`.
- Sections: `settings` (desktop + observer + autostart), `profiles` (per `.exe`).

### GUI layer

- `LuminaAppContext` wires profiles, display, and engine.
- Sliders debounced (~180 ms) before save/apply.
- System tray via `pystray`; autostart via `HKCU\...\Run` with `--tray`.

## Bindings strategy

| Setting | API |
|---------|-----|
| Brightness, contrast, gamma | GDI `SetDeviceGammaRamp` on primary display DC |
| Vibrance | NVAPI DVC |
| Hue | NVAPI hue angle |

No `psutil` — Toolhelp32 and `QueryFullProcessImageNameW` via ctypes.

## Future ecosystem

- **Mobile** — remote profile editing / observer toggle (repo TBD).
- **Web** — landing + docs on Vercel (repo TBD).
- Shared config format may stay JSON in `%APPDATA%` until a sync API exists.
