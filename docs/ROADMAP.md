# Roadmap

## LuminaSync-core (this repo)

| Phase | Status | Scope |
|-------|--------|--------|
| 1 — PoC | Done | GDI gamma + NVAPI vibrance/hue on Win11 |
| 2 — Engine | Done | Profile manager, engine loop, CLI `main.py` |
| 3 — GUI | Done | CustomTkinter UI, process picker, tray, autostart |
| 4 — Polish | In progress | Performance, icons, i18n-ready English UI |
| 5 — Packaging | Planned | PyInstaller / signed installer |

### Near-term

- [ ] App icon in tray and window title bar (`ui/Logos`)
- [ ] Optional multi-monitor profile scope
- [ ] Export/import `profiles.json`
- [ ] GitHub Actions (lint, smoke import check)

## Ecosystem

| Repo | Status | Notes |
|------|--------|--------|
| [LuminaSync-core](https://github.com/LuminaSync/LuminaSync-core) | Active | Windows desktop |
| [LuminaSync-mobile](https://github.com/LuminaSync/LuminaSync-mobile) | Empty | Remote control UI |
| [LuminaSync-web](https://github.com/LuminaSync/LuminaSync-web) | Empty | Vercel-hosted site |

## Workspace layout (local)

```
LuminaSync/
  LuminaSync-core/    ← clone this repo
  LuminaSync-mobile/
  LuminaSync-web/
```

Clone mobile/web when those projects start; keep core independent for licensing and releases.
