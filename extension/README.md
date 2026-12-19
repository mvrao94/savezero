# SaveZero Chrome Extension (Experimental)

This Manifest V3 extension is an independent, UI-driven companion to the SaveZero Python CLI. It operates only through visible Instagram controls; it does not use Instagram's private GraphQL requests or request your password.

## Install from the GitHub release

1. [Download the latest SaveZero extension ZIP](https://github.com/mvrao94/savezero/releases/latest/download/savezero-chrome-extension.zip).
2. Extract the ZIP to a folder and keep it there.
3. Open `chrome://extensions` in Chrome.
4. Enable **Developer mode**, choose **Load unpacked**, and select the extracted folder containing `manifest.json`.

This is a manual installation; the extension is not currently listed in the Chrome Web Store.

## Install from source

1. Open `chrome://extensions` in Chrome.
2. Enable **Developer mode**.
3. Choose **Load unpacked** and select this `extension` directory.

## Quick start

1. Sign in to Instagram normally. From any Instagram page, open SaveZero and choose **Open Saved in a new tab**. Chrome asks for Instagram site access; if granted, SaveZero reads the signed-in profile link from Instagram's visible navigation and opens that account's **All posts** Saved route in a separate tab. The current tab is not navigated.

   ![SaveZero ready to open Instagram Saved in a separate tab, in dark mode](https://raw.githubusercontent.com/mvrao94/savezero/main/docs/screenshots/extension-open-saved-dark.png)

2. In the new Saved tab, wait for posts to load. Review the visible-post count, check the confirmation box, and choose **Start cleanup**. The count is only for posts currently loaded; it may not represent the full collection.

   ![SaveZero confirmation before starting cleanup, in dark mode](https://raw.githubusercontent.com/mvrao94/savezero/main/docs/screenshots/extension-confirm-cleanup-dark.png)

3. Reopen SaveZero to monitor the run. Use **Pause**, **Resume**, or **Stop** as needed. If the status says **Review needed**, check the post's bookmark manually before retrying; Instagram may have applied the action before SaveZero could verify it.

   ![Example Review needed state with sample counts, in dark mode](https://raw.githubusercontent.com/mvrao94/savezero/main/docs/screenshots/extension-review-needed-dark.png)

These screenshots show sample UI states and counts; they do not show a live Instagram account.

## Settings

Open **Settings** using the gear button in the popup. Changes save automatically on this device:

- **Appearance:** Choose **System** (follows your device's appearance), **Light**, or **Dark**. SaveZero also respects your reduced-motion preference.
- **Speed:** Choose **Standard** (safest, ~760/hour), **Fast** (~1,800/hour), or **Aggressive** (risky, ~2,400/hour; higher rate-limit risk).
- **Notifications:** Toggle desktop notifications when a run finishes or pauses.

![SaveZero Settings with Dark appearance selected](https://raw.githubusercontent.com/mvrao94/savezero/main/docs/screenshots/extension-settings-dark.png)

The optional Instagram site permission is requested only when you choose **Open Saved in a new tab**. Chrome remembers the grant until you revoke it in the extension's site-access settings. It enables SaveZero to read the visible profile link and open its All posts Saved route. Opening the Saved page does not start cleanup; cleanup still requires you to reopen SaveZero, review the page, and explicitly confirm **Start cleanup**.

Keep the Instagram tab open while a run is active. The popup can be closed and reopened to check progress or pause/stop the run.

## Current scope

- Uses visible page controls and confirms the "Save" state before counting a removal.
- Processes one post at a time using the selected speed preset (**Standard** ~760/hour, **Fast** ~1,800/hour, or **Aggressive** ~2,400/hour).
- Provides a Settings page with Appearance (System, Light, Dark), Speed (Standard, Fast, Aggressive), and completion/pause Notification controls that save locally; also respects reduced-motion preferences.
- Stops for review if it cannot identify or confirm a post, if the page changes, or if Instagram displays a warning or challenge.
- Stores only run status, counts, and extension preferences (appearance theme, speed preset, and notification toggle) in local extension storage.
- Does not yet provide undo, collection selection from the popup, backups, or language-independent selectors.

The visible-post count is not the total collection size. This is an experimental tool: review the page before starting, and remember that pacing cannot guarantee Instagram will not restrict an account.

If a run needs review because Instagram's unsaved state could not be confirmed, check that post's bookmark manually before retrying; Instagram may have applied the action before SaveZero could verify it.
