# SaveZero Chrome Extension (Experimental)

This Manifest V3 extension is an independent, UI-driven companion to the SaveZero Python CLI. It operates only through visible Instagram controls; it does not use Instagram's private GraphQL requests or request your password.

## Load unpacked

1. Open `chrome://extensions` in Chrome.
2. Enable **Developer mode**.
3. Choose **Load unpacked** and select this `extension` directory.
4. Sign in to Instagram normally. From any page, choose **Open Saved in a new tab** in SaveZero. Chrome asks for Instagram site access; if granted, SaveZero reads the signed-in profile link from Instagram's visible navigation and opens that account's **All posts** Saved route in a separate tab. The current tab is not navigated.
5. In the new Saved tab, review the currently loaded-post count, check the confirmation box, and choose **Start cleanup**.

The optional Instagram site permission is requested only when you choose **Open Saved in a new tab**. Chrome remembers the grant until you revoke it in the extension's site-access settings. It enables SaveZero to read the visible profile link and open its All posts Saved route. Opening the Saved page does not start cleanup; cleanup still requires you to reopen SaveZero, review the page, and explicitly confirm **Start cleanup**.

Keep the Instagram tab open while a run is active. The popup can be closed and reopened to check progress or pause/stop the run.

## Current scope

- Uses visible page controls and confirms the "Save" state before counting a removal.
- Processes one post at a time and includes pauses based on SaveZero's existing UI-mode defaults.
- Provides an Appearance-only Settings page with System, Light, and Dark choices that save locally; also respects reduced-motion preferences.
- Stops for review if it cannot identify or confirm a post, if the page changes, or if Instagram displays a warning or challenge.
- Stores only run status and counts in local extension storage.
- Does not yet provide undo, collection selection from the popup, backups, or language-independent selectors.

The visible-post count is not the total collection size. This is an experimental tool: review the page before starting, and remember that pacing cannot guarantee Instagram will not restrict an account.

If a run needs review because Instagram's unsaved state could not be confirmed, check that post's bookmark manually before retrying; Instagram may have applied the action before SaveZero could verify it.
