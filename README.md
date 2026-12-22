# Dragonborn Control Center

I love playing games, and I recently started playing *The Elder Scrolls V: Skyrim Anniversary Edition*. I immediately fell in love with the game and its incredible community — and as an engineer, I genuinely admire the freedom the developers gave players to explore, tinker, and interact with the world.

There are already plenty of amazing trainers, mods, and cheat menus out there, but most of them require creating accounts or installing Nexus Mods, Vortex, Mod Organizer 2, SKSE, or injected DLLs. I wanted something simpler and completely transparent: a **standalone, open-source desktop companion** where you don't need to install anything else. Just run it, let it scan your own Skyrim installation, pick what you want, and play.

---

## Why This Project Is Different

- **Standalone — nothing else to install:** No Nexus Mods, no Vortex, no Mod Organizer 2, no SKSE, no injected DLLs, no accounts, and no API keys.
- **Zero hardcoded game data:** There are no static dictionaries of item IDs or plugin lists baked into the app. It dynamically reads your actual installed `.esm`, `.esp`, and `.esl` plugins, localized string tables (including **BSA v105 LZ4** archives), and real load order into a local SQLite database.
- **Open source & transparent:** No memory editing, no process injection, no executable patching, and no risky or undocumented Windows APIs. Actions go through Skyrim's own built-in developer console using documented Win32 APIs.
- **Honest status reporting:** Because nothing reads Skyrim's memory, dispatched commands are recorded honestly as **`Unconfirmed`** rather than falsely claiming live verification.

---

## Features

- **Automatic Skyrim Discovery** — Detects Steam libraries (`libraryfolders.vdf`), `appmanifest_489830.acf`, executable version (`GetFileVersionInfoW`), `Skyrim.ccc`, `plugins.txt`, `loadorder.txt`, and Creation Club / Anniversary Edition content (with manual folder override in Settings).
- **Dynamic Plugin & FormID Indexing** — Parses `.esm`, `.esp`, and `.esl` plugins (including zlib-compressed records and localized `.STRINGS`/`.ILSTRINGS`/`.DLSTRINGS`), resolves full (`00`–`FD`) and light (`FE000`–`FEFFF`) slots via each plugin's `MAST` table, tracks winning overrides, and indexes everything locally in SQLite with incremental change detection.
- **14-Page Dark-Fantasy Desktop UI (PySide6)** — Dashboard, Weapons, Bows & Ammo, Armour & Shields (with dynamic discovered set selector), Inventory, Alchemy (verified effect search & ingredient combinations), Character (+ exportable JSON presets), Skills & Perks, Spells & Shouts, NPCs (clearly separating BaseID vs. runtime ReferenceID), World & Teleport, Custom Commands (syntax-highlighted allowlisted scripts), Automation History (CSV/JSON export & favourites), and Settings.
- **In-Game Floating Overlay (`F8`)** — Press **`F8`** while playing in Borderless Windowed or Windowed mode to toggle a compact, draggable, always-on-top panel with quick stats, toggles, live SQLite item search, skills, and favourites (`Esc` hides it).
- **Built-In Safety Guardrails** —
  - Strictly matches actual game processes (`SkyrimSE.exe`, `SkyrimAE.exe`, `Skyrim.exe`) so commands are never sent to File Explorer or unrelated windows.
  - Uses DirectInput hardware scan codes with frame-safe key holds (`SendInput`) so vanilla Skyrim SE/AE accepts input reliably.
  - Detects Windows **UIPI** elevation mismatches (e.g., Skyrim running as Administrator while the app isn't) and offers a **Restart as Admin** button using the standard Windows UAC prompt.
  - Validates typed commands and custom scripts against an allowlist, blocking command chaining, newlines, shell invocations, invalid FormIDs, and wrong record types.
  - Includes **Dry Run** mode and multi-command batch confirmation.

---

## How It Works (No Memory or DLL Injection)

1. **Offline Data Discovery** — Reads plugin files and BSA archives on disk and caches normalized records in `%APPDATA%\DragonbornControlCenter\app.db`.
2. **Documented Win32 Console Automation** — Uses only standard Windows APIs:
   - `EnumWindows` / `QueryFullProcessImageNameW` to locate the Skyrim window.
   - `GetTokenInformation` to detect Administrator elevation mismatches before sending input.
   - `SetForegroundWindow` / `GetForegroundWindow` to confirm Skyrim has focus before typing.
   - `SendInput` (with `VkKeyScanW` + `MapVirtualKeyW` hardware scan codes) to open the developer console, enter the validated command, press Enter, and close the console.
   - `RegisterHotKey` (`WM_HOTKEY`) for the optional `F8` overlay toggle — no low-level keyboard hooks.

---

## Quick Start

### Option A — Portable Windows Executable
1. Download or build `DragonbornControlCenter.exe` (`dist\DragonbornControlCenter.exe`).
2. Launch it (no Python installation required).
3. On the **Dashboard**, confirm your Skyrim directory (auto-detected or selected in **Settings**) and click **Scan Game Data**.
4. Load into your Skyrim save, pick an item or stat, or press **`F8`** for the overlay.

> **Mock / Dev Mode (no Skyrim required):** Run `DragonbornControlCenter.exe --mock` to test the UI against synthetic binary `.esm`/`.esl` fixtures stored in a separate `mock_dev.db`.

### Option B — Run From Source (Python 3.12+)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m app.main
```

### Run Automated Tests
```powershell
.venv\Scripts\python.exe -m pytest -v
```

### Build the Standalone `.exe`
```powershell
scripts\build_windows.bat
```

---

## Requirements & Good-to-Know Tips

- **OS:** Windows 10 / 11 (64-bit)
- **Game:** *The Elder Scrolls V: Skyrim Special / Anniversary Edition* (owned and installed separately)
- **Overlay display mode:** For the `F8` overlay to float cleanly over the game without flickering or resolution switches, run Skyrim in **Borderless Windowed** or **Windowed** mode (`SkyrimPrefs.ini`: `bFull Screen=0`, `bBorderless=1`, or enable **Windowed Mode + Borderless** in the Skyrim Launcher).
- **Administrator / UIPI:** If `SkyrimSE.exe` runs as Administrator, click **Restart as Admin** on the Dashboard (or run `DragonbornControlCenter.exe` as Administrator) so Windows allows `SendInput` keystrokes to reach the game.
- **No live memory readback:** The app cannot read your live HP, inventory, or confirm console execution without SKSE/DLLs, which are intentionally excluded to keep this companion standalone and lightweight.
- **No copyrighted game assets:** This repository contains zero Skyrim assets, meshes, textures, plugins, or proprietary files.

---

## Project Structure

```text
app/         Application entry point & composition root
core/        JSON config, writable paths, logging, crash reports, event bus
discovery/   Steam VDF/registry, Skyrim install, TES4 header & load-order resolution
parser/      Pure-Python TES4 binary reader, BSA v105 LZ4, .STRINGS, FormID resolver
database/    Versioned SQLite schema, repository & incremental indexing service
commands/    Typed commands, builder, validator, queue, Win32 input & hotkey manager
services/    Game detection, search, history export, presets & dev-only mock fixture builder
ui/          PySide6 dark-fantasy desktop UI (14 pages) + floating F8 overlay
scripts/     Icon/version generator & Windows PyInstaller build script
tests/       Automated pytest suite (parser, FormIDs, BSA v105, DB, commands, Win32, overlay)
```

---

## Status & Personal-Use Note

This is an open-source, personal-use companion built out of love for Skyrim and clean Windows engineering. Contributions, bug reports, and improvements are always welcome!

See [DEVELOPMENT.md](DEVELOPMENT.md) for parser research notes, architectural decisions, and phase history.
