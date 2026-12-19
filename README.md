<p align="center">
  <img src="extension/icons/icon128.png" alt="SaveZero logo" width="112">
</p>

<h1 align="center">SaveZero</h1>

[![Python 3.10-3.14](https://img.shields.io/badge/python-3.10--3.14-blue.svg)](https://www.python.org/downloads/)
[![CI](https://github.com/mvrao94/savezero/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mvrao94/savezero/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Selenium](https://img.shields.io/badge/Selenium-4.15+-green.svg)](https://www.selenium.dev/)

**SaveZero** is a self-healing Python automation tool designed to help manage large Instagram saved collections while pacing requests and stopping when common action-block signals are detected. It cannot guarantee that Instagram will not restrict an account.

---

## ✨ Features

- ⚡ **Dual Execution Modes**:
  - **In-Browser API Mode (Default)**: Captures Instagram's web GraphQL unsave request from a UI action when needed, caches the request template locally (`~/.savezero_graphql_cache.json`), and replays it in the authenticated Chrome session. Configured delays and cooldowns apply; actual throughput varies. It reports completion only when Instagram displays a recognized empty-collection state.
  - **Visual UI Mode**: Traverses the grid, opens post dialogs, and uses Selenium clicks, with a JavaScript click fallback when a click is intercepted.
- 🛡️ **Tiered Milestone Cooldowns**:
  - Micro-breaks (randomized 30s to 60s every 40 cleared posts).
  - **15-minute pause every 1,000 cleared posts**.
  - **1-hour pause every 2,000 cleared posts**.
- 🔄 **Self-Healing Session Recovery**:
  - Attempts to recover from detectable Chrome DevTools disconnections by restarting Chrome during the current run. Progress is kept in memory and is not restored after a process restart.
- 🎯 **Dynamic Selector Resolution**:
  - Decoupled from fragile, obfuscated CSS classes (e.g. `._aagw`); relies on relative XPaths, semantic ARIA labels, and media IDs decoded from shortcodes or standalone Instagram image cache keys.
- 🔒 **Password Not Requested**:
  - You authenticate in a dedicated local Chrome profile (`~/.savezero_session`). The profile and cached request template persist locally; keep them private.

---

## 📋 Prerequisites

- **Python 3.10+** installed.
- **Google Chrome** installed.

GitHub Actions tests Python 3.10-3.14 on Linux, Windows, and macOS; builds and installs the distributions; and runs lint and security checks. CI tests are browserless and do not sign in to Instagram or change saved posts.

---

## 🚀 Quickstart

### 1. Clone the Repository
```bash
git clone https://github.com/mvrao94/savezero.git
cd savezero
```

### 2. Optional Manual Installation
```bash
python -m pip install .
```
This installs the package, its dependencies, and the `savezero` command. The launchers can also create a project-local `.venv` and install missing dependencies automatically.

### 3. Optional Configuration
Command-line arguments are sufficient for normal package usage; no `.env` file is required:
```bash
savezero --username your_instagram_username --mode api
```

To keep a username, mode, or runtime tuning values as defaults, copy the example environment file:
```bash
# On Linux / macOS:
cp .env.example .env

# On Windows (PowerShell):
copy .env.example .env
```

Open `.env` and set any desired defaults:
```env
INSTAGRAM_USERNAME=your_instagram_username
CLEANER_MODE=api
```

### 4. Run the Script

**On Windows:**
```powershell
.\run.bat --username your_instagram_username
```
You can also run `run.bat` without arguments when `INSTAGRAM_USERNAME` is set in `.env`; otherwise it prompts for the username.
When `--mode` is omitted, the launcher uses the fast in-browser API mode by default. Add `--mode ui` to use visual browser clicks instead.

**On Linux / macOS:**
```bash
chmod +x run.sh
./run.sh --username your_instagram_username
```
You can also run `./run.sh` without arguments when `INSTAGRAM_USERNAME` is set in `.env`; otherwise it prompts for the username.
The launcher prefers a local `.venv`, creates one when possible, and installs missing dependencies. When using WSL or Git Bash on Windows without `python3-venv`, it can use a dependency-ready `python.exe` installation.

**Direct Python CLI:**
```bash
python cleaner.py --username your_instagram_username
```
For this command, install the package and its dependencies first with `python -m pip install .` (or let `run.bat` / `run.sh` handle setup automatically).

**Installed CLI:**
```bash
savezero --username your_instagram_username
savezero --url "https://www.instagram.com/your_username/saved/all-posts/"
```

### Experimental Chrome extension

SaveZero also includes an experimental, UI-driven Chrome extension that can be opened from any tab. On demand, it requests Instagram site access to open a separate Saved tab; cleanup only runs there after explicit confirmation and confirms each unsave in the visible page. It does not use Instagram's private GraphQL requests. [Download the latest extension ZIP](https://github.com/mvrao94/savezero/releases/latest/download/savezero-chrome-extension.zip), extract it, and load the extracted folder from `chrome://extensions` with Developer mode enabled. See the [extension setup, screenshots, and limitations](extension/README.md).

---

## 🛠️ CLI Options

The supported command-line options override corresponding `.env` defaults directly:

```bash
python cleaner.py --help
# or, after pip install .:
savezero --help

usage: cleaner.py [-h] [-u USERNAME] [-m {api,ui}] [--url URL]

SaveZero - Programmatically traverse and unsave thousands of Instagram saved posts.

options:
  -h, --help            show this help message and exit
  -u, --username USERNAME
                        Instagram username to clear saved posts for.
  -m, --mode {api,ui}   Clearing engine mode: 'api' (in-browser request
                        replay) or 'ui' (visual modal clicks).
  --url URL             Direct custom URL for a specific saved collection.

Examples:
  python cleaner.py --username your_instagram_username
  run.bat --username your_instagram_username
  ./run.sh --username your_instagram_username
  savezero --username your_instagram_username
  savezero --url https://www.instagram.com/your_username/saved/all-posts/

If --username is omitted, INSTAGRAM_USERNAME is read from .env; otherwise SaveZero prompts for it.
The run.bat and run.sh launchers create a project environment and install missing dependencies automatically.
```

---

## ⚙️ Environment Variables (`.env`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `INSTAGRAM_USERNAME` | *(Optional)* | Default username; `--username` takes precedence |
| `TARGET_SAVED_URL` | Username's `/saved/all-posts/` URL | Collection URL; `--url` takes precedence |
| `CLEANER_MODE` | `api` | Default mode; `--mode` takes precedence |
| `CHROME_USER_DATA_DIR` | `~/.savezero_session` | Persistent local Chrome profile directory |
| `CHROME_PROFILE_NAME` | `Default` | Chrome profile directory within the user-data directory |
| `API_MIN_DELAY` | `1.2` | Minimum seconds between API unsaves |
| `API_MAX_DELAY` | `2.0` | Maximum seconds between API unsaves |
| `MIN_ACTION_DELAY` | `3.5` | Minimum seconds between UI actions |
| `MAX_ACTION_DELAY` | `6.0` | Maximum seconds between UI actions |
| `MICRO_DELAY_MIN` | `0.8` | Minimum pause around UI actions |
| `MICRO_DELAY_MAX` | `1.8` | Maximum pause around UI actions |
| `BATCH_SIZE_BEFORE_PAUSE` | `40` | Posts cleared before taking a quick micro-rest |
| `BATCH_PAUSE_MIN` | `30.0` | Minimum micro-rest duration (seconds) |
| `BATCH_PAUSE_MAX` | `60.0` | Maximum micro-rest duration (seconds) |
| `PAUSE_EVERY_1000_MINUTES` | `15` | Minutes to rest after each 1,000 posts cleared in the current run |
| `PAUSE_EVERY_2000_MINUTES` | `60` | Minutes to rest after each 2,000 posts cleared in the current run |
| `MAX_POST_RETRIES` | `3` | Maximum retries per post |
| `MAX_IDLE_SCROLLS` | `5` | Empty scans before stopping |
| `MODAL_TIMEOUT` | `10` | Seconds to wait for a post dialog |
| `ELEMENT_TIMEOUT` | `6` | Seconds to wait for a UI element |

Invalid, negative, or non-finite timing settings stop startup with an error instead of silently using a default.

---

## 🔐 How Authentication Works

1. On the first run, the script opens a dedicated Google Chrome automation window. Log into your Instagram account and complete 2FA there if prompted.
2. SaveZero continues when Instagram renders the saved-post grid or a recognized empty-collection message, such as “Save photos and videos to your collection.”
3. A blank or unrendered Saved page is not treated as an empty collection; the script waits up to five minutes for login or page loading to complete, then stops without claiming completion.
4. **Future runs reuse the dedicated Chrome profile in `~/.savezero_session`.**

---

## 🛡️ Rate-Limiting & Safety Recommendations

- **Unsave Actions**: Unsaving changes your saved library, but it is still subject to Instagram's rate limits and account restrictions.
- **Velocity Management**: Instagram may restrict activity. Built-in delays and milestone pauses do not guarantee that restrictions will be avoided or reset.
- **Action-Block Detection**: API mode stops on HTTP 429 or an HTTP 400 response containing `"checkpoint_required"`. Both modes scan for known action-block indicators, but detection is not comprehensive.
- **Safe Stop (`Ctrl+C`)**: During processing, `Ctrl+C` prints a summary and attempts to close Chrome. The local profile persists; an invalid or unverified GraphQL cache may be cleared.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

---

## ⚠️ Legal & Trademark Disclaimer
SaveZero is an independent open-source project and is not affiliated with, sponsored by, or endorsed by Meta Platforms, Inc. or Instagram. "Instagram", "Insta", and "Meta" are registered trademarks of Meta Platforms, Inc. This tool is intended for personal management of a user's own saved collection. Use responsibly in accordance with platform terms.
