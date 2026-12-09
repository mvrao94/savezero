(() => {
  if (window.__savezeroContentLoaded) {
    return;
  }
  window.__savezeroContentLoaded = true;

  const STATE_KEY = "savezero.extensionState";
  const SPEED_KEY = "savezero.speed";
  const EMPTY_MARKERS = [
    "no saved posts",
    "you haven't saved any posts",
    "save photos and videos to your collection",
    "posts you save will appear here"
  ];
  const ACTION_BLOCK_MARKERS = [
    "try again later",
    "we restrict certain activity",
    "please wait a few minutes",
    "challenge_required",
    "checkpoint_required"
  ];
  
  // Speed settings
  let MIN_ACTION_DELAY_MS = 3500;
  let MAX_ACTION_DELAY_MS = 6000;
  let BATCH_SIZE = 40;
  let BATCH_PAUSE_MIN_MS = 30000;
  let BATCH_PAUSE_MAX_MS = 60000;
  const PAUSE_EVERY_1000_MS = 15 * 60 * 1000;
  const PAUSE_EVERY_2000_MS = 60 * 60 * 1000;

  let state = null;
  let runActive = false;
  let pauseRequested = false;
  let stopRequested = false;

  async function loadSpeedSettings() {
    const result = await chrome.storage.local.get(SPEED_KEY);
    const speed = result[SPEED_KEY] || "standard";
    
    if (speed === "aggressive") {
      // Aggressive mode: ~2,400/hour (highest risk)
      MIN_ACTION_DELAY_MS = 1000;
      MAX_ACTION_DELAY_MS = 1800;
      BATCH_SIZE = 80;
      BATCH_PAUSE_MIN_MS = 10000;
      BATCH_PAUSE_MAX_MS = 20000;
    } else if (speed === "fast") {
      // Fast mode: ~1,800/hour (moderate risk)
      MIN_ACTION_DELAY_MS = 1500;
      MAX_ACTION_DELAY_MS = 2500;
      BATCH_SIZE = 60;
      BATCH_PAUSE_MIN_MS = 15000;
      BATCH_PAUSE_MAX_MS = 30000;
    } else {
      // Standard mode: ~760/hour (safest)
      MIN_ACTION_DELAY_MS = 3500;
      MAX_ACTION_DELAY_MS = 6000;
      BATCH_SIZE = 40;
      BATCH_PAUSE_MIN_MS = 30000;
      BATCH_PAUSE_MAX_MS = 60000;
    }
  }

  class StopRequested extends Error {}
  class NeedsAttention extends Error {}
  class ActionBlocked extends Error {}

  function initialState(tabId) {
    return {
      tabId,
      status: "idle",
      removedCount: 0,
      skippedCount: 0,
      message: "Ready when you are.",
      updatedAt: Date.now()
    };
  }

  async function persist(patch) {
    state = { ...state, ...patch, updatedAt: Date.now() };
    await chrome.storage.local.set({ [STATE_KEY]: state });
    return state;
  }

  function isInstagramHost(hostname) {
    return hostname === "www.instagram.com" || hostname === "instagram.com";
  }

  function getPostAnchors() {
    const anchors = [...document.querySelectorAll("a[href]")];
    const unique = new Map();
    for (const anchor of anchors) {
      const rect = anchor.getBoundingClientRect();
      if (!rect.width && !rect.height) {
        continue;
      }
      try {
        const url = new URL(anchor.href);
        if (!isInstagramHost(url.hostname)) {
          continue;
        }
        const match = url.pathname.match(/(?:^|\/)(p|reel)\/([^/]+)/);
        if (match) {
          unique.set(`/${match[1]}/${match[2]}/`, anchor);
        }
      } catch {
        continue;
      }
    }
    return [...unique.entries()].map(([path, anchor]) => ({
      path,
      anchor
    }));
  }

  function isSavedCollectionPage() {
    return isInstagramHost(location.hostname) &&
      location.pathname.toLowerCase().includes("/saved/");
  }

  function visiblePostCount() {
    return getPostAnchors().length;
  }

  function hasExplicitEmptyState() {
    const mainText = document.querySelector("main")?.innerText?.toLowerCase() || "";
    return EMPTY_MARKERS.some((marker) => mainText.includes(marker));
  }

  function findActionBlock() {
    const alertText = [...document.querySelectorAll('[role="alert"], [role="dialog"]')]
      .map((element) => element.innerText || "")
      .join(" ")
      .toLowerCase();
    return ACTION_BLOCK_MARKERS.find((marker) => alertText.includes(marker));
  }

  function getUnsaveConfirmationSnapshot() {
    return new Map(
      [...document.querySelectorAll('[role="alert"], [role="status"]')].map((element) => [
        element,
        (element.innerText || element.textContent || "").toLowerCase()
      ])
    );
  }

  function hasNewUnsaveConfirmation(previousMessages) {
    return [...document.querySelectorAll('[role="alert"], [role="status"]')].some((element) => {
      const message = (element.innerText || element.textContent || "").toLowerCase();
      const isConfirmation =
        /\bremoved from (?:your )?(?:saved|collection)\b/.test(message) ||
        /\b(?:post|photo|video|reel) (?:was |has been )?unsaved\b/.test(message);
      return isConfirmation && previousMessages.get(element) !== message;
    });
  }

  function getControls(dialog) {
    const controls = [...dialog.querySelectorAll('button, [role="button"]')].filter((control) => {
      const style = getComputedStyle(control);
      const rect = control.getBoundingClientRect();
      return rect.width > 0 &&
        rect.height > 0 &&
        style.display !== "none" &&
        style.visibility !== "hidden" &&
        style.opacity !== "0" &&
        control.getAttribute("aria-hidden") !== "true" &&
        control.getAttribute("aria-disabled") !== "true" &&
        !control.disabled;
    });
    return controls.filter((control) =>
      !controls.some((candidate) => candidate !== control && control.contains(candidate))
    );
  }

  function controlLabels(control) {
    return [
      control.getAttribute("aria-label") || "",
      control.getAttribute("title") || "",
      control.innerText || "",
      ...[...control.querySelectorAll("[aria-label], [title]")].flatMap((element) => [
        element.getAttribute("aria-label") || "",
        element.getAttribute("title") || ""
      ])
    ].map((value) => value.trim().toLowerCase()).filter(Boolean);
  }

  function findSaveControl(dialog) {
    return getControls(dialog).find((control) =>
      controlLabels(control).some((label) =>
        /^(save|save to collection|add to saved|save post)$/.test(label)
      )
    );
  }

  function findUnsaveControl(dialog) {
    return getControls(dialog).find((control) =>
      controlLabels(control).some((label) =>
        /^(remove|unsave|saved)$/.test(label) ||
        /^(remove from saved|remove from collection|unsave post)$/.test(label)
      )
    );
  }

  async function controlledDelay(milliseconds) {
    const end = Date.now() + milliseconds;
    while (Date.now() < end) {
      await waitForControl();
      await new Promise((resolve) => setTimeout(resolve, Math.min(250, end - Date.now())));
    }
  }

  async function waitForControl() {
    while (pauseRequested && !stopRequested) {
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    if (stopRequested) {
      throw new StopRequested();
    }
  }

  async function waitFor(predicate, timeoutMs, description) {
    const end = Date.now() + timeoutMs;
    while (Date.now() < end) {
      await waitForControl();
      const result = predicate();
      if (result) {
        return result;
      }
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
    throw new NeedsAttention(`Could not confirm ${description}.`);
  }

  async function closeDialog(dialog) {
    const closeControl = getControls(dialog).find((control) =>
      controlLabels(control).some((label) => label === "close" || label === "close dialog")
    );
    if (closeControl) {
      closeControl.click();
    } else {
      document.dispatchEvent(new KeyboardEvent("keydown", {
        key: "Escape",
        code: "Escape",
        bubbles: true
      }));
    }
    await waitFor(() => !document.querySelector('[role="dialog"]'), 3000, "the post dialog to close");
  }

  async function processPost(path) {
    if (!isSavedCollectionPage()) {
      throw new NeedsAttention("The Instagram page changed. Review it before continuing.");
    }
    if (findActionBlock()) {
      throw new ActionBlocked(
        "Instagram displayed a warning or challenge. SaveZero stopped; review it in Instagram."
      );
    }

    const item = getPostAnchors().find((candidate) => candidate.path === path);
    if (!item) {
      throw new NeedsAttention("A post disappeared before it could be opened. Review the collection.");
    }

    item.anchor.scrollIntoView({ block: "center", behavior: "auto" });
    item.anchor.click();
    const dialog = await waitFor(
      () => document.querySelector('[role="dialog"]'),
      8000,
      "the post dialog to open"
    );

    if (findActionBlock()) {
      throw new ActionBlocked(
        "Instagram displayed a warning or challenge. SaveZero stopped; review it in Instagram."
      );
    }

    const unsaveControl = findUnsaveControl(dialog);
    if (!unsaveControl) {
      if (findSaveControl(dialog)) {
        await closeDialog(dialog);
        return "skipped";
      }
      throw new NeedsAttention(
        "SaveZero could not identify the saved-state control. No action was taken."
      );
    }

    const previousUnsaveMessages = getUnsaveConfirmationSnapshot();
    unsaveControl.click();
    await waitFor(() => {
      const currentDialog = document.querySelector('[role="dialog"]');
      return (currentDialog && findSaveControl(currentDialog)) ||
        hasNewUnsaveConfirmation(previousUnsaveMessages);
    }, 10000, "that the post is unsaved; check it manually before retrying because the action may already have succeeded");

    await closeDialog(document.querySelector('[role="dialog"]') || dialog);
    return "removed";
  }

  async function cooldown() {
    const count = state.removedCount;
    if (count > 0 && count % 2000 === 0) {
      await persist({ message: "Taking a longer rest before continuing." });
      await controlledDelay(PAUSE_EVERY_2000_MS);
      return;
    }
    if (count > 0 && count % 1000 === 0) {
      await persist({ message: "Taking a longer rest before continuing." });
      await controlledDelay(PAUSE_EVERY_1000_MS);
      return;
    }
    if (count > 0 && count % BATCH_SIZE === 0) {
      await persist({ message: "Taking a short rest before continuing." });
      const pause = BATCH_PAUSE_MIN_MS +
        Math.random() * (BATCH_PAUSE_MAX_MS - BATCH_PAUSE_MIN_MS);
      await controlledDelay(pause);
      return;
    }
    const delay = MIN_ACTION_DELAY_MS +
      Math.random() * (MAX_ACTION_DELAY_MS - MIN_ACTION_DELAY_MS);
    await controlledDelay(delay);
  }

  async function executeRun() {
    try {
      await persist({ status: "running", message: "Starting cleanup." });
      let idleScans = 0;
      const visited = new Set();

      while (true) {
        await waitForControl();
        if (!isSavedCollectionPage()) {
          throw new NeedsAttention("The saved-post page is no longer open.");
        }
        if (findActionBlock()) {
          throw new ActionBlocked(
            "Instagram displayed a warning or challenge. SaveZero stopped; review it in Instagram."
          );
        }

        const next = getPostAnchors().find((item) => !visited.has(item.path));
        if (!next) {
          if (hasExplicitEmptyState()) {
            await persist({ status: "completed", message: "Instagram shows no saved posts in this collection." });
            return;
          }
          idleScans += 1;
          if (idleScans >= 5) {
            const totalProcessed = state.removedCount + state.skippedCount;
            let message;
            
            if (totalProcessed === 0) {
              message = "No posts were processed. The visible posts may have already been unsaved, or Instagram isn't loading properly. Refresh the page and try again.";
            } else if (state.removedCount > 0) {
              message = `Processed ${totalProcessed} post${totalProcessed === 1 ? '' : 's'}. No more posts loaded after scrolling. If you see posts still visible, they may already be unsaved. Refresh to confirm.`;
            } else {
              message = `Checked ${totalProcessed} post${totalProcessed === 1 ? '' : 's'} - all were already unsaved. No more posts loaded. Refresh Instagram to confirm the collection state.`;
            }
            
            throw new NeedsAttention(message);
          }
          window.scrollTo({ top: document.body.scrollHeight, behavior: "auto" });
          await controlledDelay(2000);
          continue;
        }

        idleScans = 0;
        visited.add(next.path);
        await persist({
          status: "running",
          message: `Checking post ${state.removedCount + state.skippedCount + 1}.`
        });

        const result = await processPost(next.path);
        if (result === "removed") {
          await persist({
            removedCount: state.removedCount + 1,
            message: "Post removed successfully."
          });
        } else {
          await persist({
            skippedCount: state.skippedCount + 1,
            message: "Post was already unsaved."
          });
        }
        await cooldown();
      }
    } catch (error) {
      if (error instanceof StopRequested) {
        await persist({
          status: "stopped",
          message: "Stopped. Check Instagram before starting another cleanup."
        });
      } else if (error instanceof ActionBlocked) {
        await persist({ status: "needs_attention", message: error.message });
      } else if (error instanceof NeedsAttention) {
        await persist({ status: "needs_attention", message: error.message });
      } else {
        await persist({
          status: "needs_attention",
          message: `SaveZero stopped because of an unexpected page error: ${error.message}`
        });
      }
    } finally {
      runActive = false;
      pauseRequested = false;
      stopRequested = false;
    }
  }

  async function getSnapshot(tabId) {
    // Always read fresh from storage, don't trust in-memory state
    const result = await chrome.storage.local.get(STATE_KEY);
    const stored = result[STATE_KEY];
    
    if (stored && stored.tabId === tabId) {
      state = stored;
      if (!runActive && (state.status === "running" || state.status === "paused")) {
        await persist({
          status: "needs_attention",
          message: "The page was refreshed or the run was interrupted. Verify Instagram before continuing."
        });
      }
      return {
        state,
        visiblePostCount: isSavedCollectionPage() ? visiblePostCount() : 0
      };
    } else {
      // No stored state for this tab - return fresh initial state
      const freshState = initialState(tabId);
      return {
        state: freshState,
        visiblePostCount: isSavedCollectionPage() ? visiblePostCount() : 0
      };
    }
  }

  async function handleMessage(message) {
    const tabId = message.tabId;
    if (!Number.isInteger(tabId)) {
      throw new Error("Could not identify the Instagram tab.");
    }

    if (message.type === "SAVEZERO_PING") {
      return getSnapshot(tabId);
    }

    if (message.type === "SAVEZERO_START") {
      if (!isSavedCollectionPage()) {
        throw new Error("Open an Instagram saved-post collection before starting.");
      }
      
      // Always start fresh - ignore any stored state
      if (runActive) {
        throw new Error("A cleanup is already active. Switch to its Instagram tab to control it.");
      }
      
      if (!visiblePostCount()) {
        throw new Error("No saved posts are currently visible. Wait for the collection to load.");
      }
      
      await loadSpeedSettings();
      runActive = true;
      pauseRequested = false;
      stopRequested = false;
      
      // Create fresh state with zero counts
      state = {
        ...initialState(tabId),
        status: "running",
        message: "Starting cleanup."
      };
      await persist(state);
      void executeRun();
      return { state, visiblePostCount: visiblePostCount() };
    }

    // For pause/resume/stop, load stored state if needed
    const storedResult = await chrome.storage.local.get(STATE_KEY);
    const stored = storedResult[STATE_KEY];
    if (!state || !runActive) {
      state = stored || initialState(tabId);
    }

    if (!runActive || state.tabId !== tabId) {
      throw new Error("There is no active cleanup in this tab.");
    }
    if (message.type === "SAVEZERO_PAUSE") {
      pauseRequested = true;
      return { state: await persist({ status: "paused", message: "Paused. Resume when you are ready." }) };
    }
    if (message.type === "SAVEZERO_RESUME") {
      pauseRequested = false;
      return { state: await persist({ status: "running", message: "Cleanup resumed." }) };
    }
    if (message.type === "SAVEZERO_STOP") {
      stopRequested = true;
      pauseRequested = false;
      return { state: await persist({ status: "running", message: "Stopping after the current check." }) };
    }
    throw new Error("Unsupported SaveZero command.");
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (!message?.type?.startsWith("SAVEZERO_")) {
      return false;
    }
    void handleMessage(message)
      .then(sendResponse)
      .catch((error) => sendResponse({ error: error.message || "SaveZero could not complete that action." }));
    return true;
  });
})();
