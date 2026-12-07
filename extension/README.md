# SaveZero Chrome Extension (Experimental)

This Manifest V3 extension is an independent, UI-driven companion to the SaveZero Python CLI. It operates only on the Instagram saved-post page open in the active tab; it does not use Instagram's private GraphQL requests or request your password.

## Load unpacked

1. Open `chrome://extensions` in Chrome.
2. Enable **Developer mode**.
3. Choose **Load unpacked** and select this `extension` directory.
4. Sign in to Instagram normally and open the saved collection you want to clean up.
5. Open SaveZero, review the currently loaded-post count, check the confirmation box, and choose **Start cleanup**.

Keep the Instagram tab open while a run is active. The popup can be closed and reopened to check progress or pause/stop the run.

## Current scope

- Uses visible page controls and confirms the "Save" state before counting a removal.
- Processes one post at a time and includes pauses based on SaveZero's existing UI-mode defaults.
- Offers System, Light, and Dark appearance choices, saves the selection locally, and respects reduced-motion preferences.
- Stops for review if it cannot identify or confirm a post, if the page changes, or if Instagram displays a warning or challenge.
- Stores only run status and counts in local extension storage.
- Does not yet provide undo, collection selection from the popup, backups, or language-independent selectors.

The visible-post count is not the total collection size. This is an experimental tool: review the page before starting, and remember that pacing cannot guarantee Instagram will not restrict an account.
