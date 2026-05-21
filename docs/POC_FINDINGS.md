# PoC findings (Windows 11)

Historical notes from `scripts/poc_test.py` and `scripts/poc_panel_color_test.py`.

## GDI gamma (brightness / contrast / gamma)

- `GetDC(NULL)` fails on Windows 11; use `EnumDisplayMonitors` + `CreateDCW("DISPLAY", device)` for the primary monitor.
- LUT algorithm aligned with NVIDIA panel behavior (see NvAPIWrapper discussion #20).

## NVAPI Digital Vibrance

- Requires **64-bit Python** and `nvapi64.dll` from the NVIDIA driver.
- Driver scale is often 0–63; UI uses 0–100% with conversion in `vibrance_percent_to_level`.
- Registry-only tools (e.g. NVTweak) may be read-only on newer drivers — prefer NVAPI session.

## HDR / hybrid graphics

- HDR desktops may limit or ignore gamma ramp changes; test on target hardware.
- Laptops with MUX/offload: primary display handle must match the active NVIDIA output.

## Validation commands

```powershell
python scripts/poc_test.py
python scripts/poc_panel_color_test.py
```

These scripts are for manual validation only; the production app uses `core/bindings/`.
