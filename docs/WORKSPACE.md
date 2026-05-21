# Local workspace and Git remotes

## Target folder layout

```
D:\CODES\LuminaSync\
  LuminaSync-core\      ← this repository (git root)
  LuminaSync-mobile\    ← clone https://github.com/LuminaSync/LuminaSync-mobile
  LuminaSync-web\       ← clone https://github.com/LuminaSync/LuminaSync-web
```

## Publish core to the LuminaSync org

From the current project root (before or after moving into `LuminaSync-core`):

```powershell
git remote set-url origin https://github.com/LuminaSync/LuminaSync-core.git
git push -u origin main
```

If the org repo was created with a LICENSE on GitHub (empty commit):

```powershell
git pull origin main --allow-unrelated-histories --no-edit
git push -u origin main
```

## Move project into `LuminaSync-core` (preserve Git history)

**Recommended** — move the whole repo folder (`.git` stays inside):

```powershell
cd D:\CODES

# 1) Rename current repo folder to LuminaSync-core
Rename-Item -Path LuminaSync -NewName LuminaSync-core

# 2) Create parent workspace and place core inside it
New-Item -ItemType Directory -Path LuminaSync -Force
Move-Item -Path LuminaSync-core -Destination LuminaSync\LuminaSync-core

# 3) Placeholders for future repos
New-Item -ItemType Directory -Path LuminaSync\LuminaSync-mobile -Force
New-Item -ItemType Directory -Path LuminaSync\LuminaSync-web -Force

# 4) Point remote at org core repo and push
cd LuminaSync\LuminaSync-core
git remote set-url origin https://github.com/LuminaSync/LuminaSync-core.git
git push -u origin main
```

### Clone mobile / web later

```powershell
cd D:\CODES\LuminaSync
git clone https://github.com/LuminaSync/LuminaSync-mobile.git
git clone https://github.com/LuminaSync/LuminaSync-web.git
```

## Alternative: `git mv` inside the repo (not recommended for whole-tree move)

`git mv` is for moving **tracked files** within a repository. Moving the entire root into a subfolder would rewrite all paths in history and is awkward on Windows. Prefer the **folder rename** approach above.

## After moving paths

Update shortcuts, autostart registry, and your IDE workspace root to:

`D:\CODES\LuminaSync\LuminaSync-core`

Re-enable “Start with Windows” once from the GUI so the Run key points at the new `gui_main.py` path.
