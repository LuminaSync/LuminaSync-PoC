# LuminaSync PoC

[![Status: Archived](https://img.shields.io/badge/status-archived-lightgrey)](https://github.com/LuminaSync/LuminaSync-PoC)

Historical **proof-of-concept** and validation work for [LuminaSync Core](https://github.com/LuminaSync/LuminaSync-core). This repository is **read-only / archived** after the production engine shipped; it remains public for transparency and for anyone reproducing Win11 + NVIDIA tests.

## What was validated

Before building the desktop app, these scripts confirmed:

| Area | Finding |
|------|---------|
| GDI gamma (brightness, contrast, gamma) | `GetDC(NULL)` fails on Windows 11; use `EnumDisplayMonitors` + `CreateDCW` for the primary display |
| NVAPI Digital Vibrance | Requires **64-bit Python** and `nvapi64.dll`; driver scale often 0–63, UI uses 0–100% |
| HDR / hybrid graphics | Gamma ramp may be ignored under HDR; test on target hardware |

Full notes: [docs/POC_FINDINGS.md](docs/POC_FINDINGS.md).

## Repository contents

```
scripts/
  poc_test.py              # GDI + NVAPI smoke tests
  poc_panel_color_test.py  # Panel-style color experiments
docs/
  ARCHITECTURE.md          # Ecosystem architecture (snapshot)
  POC_FINDINGS.md          # Win11 validation results
  ROADMAP.md               # Historical phases
  WORKSPACE.md             # Local multi-repo layout
```

Production bindings live in **LuminaSync-core** under `core/bindings/` — do not treat `scripts/` here as the maintained API.

## How to run (historical)

Windows 11, Python 3.11+ **64-bit**, NVIDIA desktop GPU recommended:

```powershell
cd path\to\LuminaSync-PoC
python scripts/poc_test.py
python scripts/poc_panel_color_test.py
```

## Relationship to the ecosystem

| Repository | Status |
|------------|--------|
| [LuminaSync-core](https://github.com/LuminaSync/LuminaSync-core) | **Active** — Windows GUI + engine |
| [LuminaSync-mobile](https://github.com/LuminaSync/LuminaSync-mobile) | Planned — LAN remote control |
| [LuminaSync-web](https://github.com/LuminaSync/LuminaSync-web) | Planned — Vercel landing site |
| **LuminaSync-PoC** | **Archived** — this repo |

## Documentation

| File | Description |
|------|-------------|
| [docs/PROJECT.md](docs/PROJECT.md) | Archived repo scope |
| [docs/POC_FINDINGS.md](docs/POC_FINDINGS.md) | Win11 validation results |

## Contributing

This repo is archived. Please open issues and pull requests on [LuminaSync-core](https://github.com/LuminaSync/LuminaSync-core) instead. For documentation-only fixes here, use small PRs with `docs:` commits per [CONTRIBUTING.md](CONTRIBUTING.md).

## License

No separate license file in this archive; scripts and docs follow the same open-source intent as the core project (GPL-3.0 on [LuminaSync-core](https://github.com/LuminaSync/LuminaSync-core)). If you reuse snippets, comply with GPL-3.0 when combined with core code.
