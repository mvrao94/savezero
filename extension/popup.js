const startButton = document.querySelector("#start-button");
const pauseButton = document.querySelector("#pause-button");
const resumeButton = document.querySelector("#resume-button");
const stopButton = document.querySelector("#stop-button");
const confirmAction = document.querySelector("#confirm-action");
const pageLabel = document.querySelector("#page-label");
const connectionMessage = document.querySelector("#connection-message");
const runCard = document.querySelector("#run-card");
const statusChip = document.querySelector("#status-chip");
const runMessage = document.querySelector("#run-message");
const removedCount = document.querySelector("#removed-count");
const skippedCount = document.querySelector("#skipped-count");
const activityBar = document.querySelector("#activity-bar");
const errorMessage = document.querySelector("#error-message");
const themeTrigger = document.querySelector("#theme-trigger");
const themeOptionsPanel = document.querySelector("#theme-options");
const themeOptions = document.querySelectorAll('input[name="theme"]');

let activeTab;
let currentState;
let isSavedPage = false;
let visiblePostCount = 0;
let runInAnotherTab = false;
const THEME_STORAGE_KEY = "savezero.theme";

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = !message;
}

function applyTheme(theme) {
  const themeName = theme === "light" ? "Light" : theme === "dark" ? "Dark" : "System";
  themeOptions.forEach((option) => {
    option.checked = option.value === theme;
  });
  themeTrigger.setAttribute("aria-label", `Appearance settings. Current theme: ${themeName}`);
  themeTrigger.title = `Appearance: ${themeName}`;
  if (theme === "light" || theme === "dark") {
    document.documentElement.dataset.theme = theme;
  } else {
    delete document.documentElement.dataset.theme;
  }
}

async function loadTheme() {
  const result = await chrome.storage.local.get(THEME_STORAGE_KEY);
  const savedTheme = result[THEME_STORAGE_KEY];
  applyTheme(["light", "dark"].includes(savedTheme) ? savedTheme : "system");
}

function isActiveRun(state) {
  return state && (state.status === "running" || state.status === "paused");
}

function render() {
  const stateBelongsToTab = currentState && currentState.tabId === activeTab?.id;
  runInAnotherTab = isActiveRun(currentState) && !stateBelongsToTab;

  const state = stateBelongsToTab ? currentState : null;
  const ready = isSavedPage && visiblePostCount > 0 && !runInAnotherTab;
  const busy = state && isActiveRun(state);

  connectionMessage.textContent = runInAnotherTab
    ? "A cleanup is active in another Instagram tab. Switch to that tab to control it."
    : isSavedPage
      ? visiblePostCount > 0
        ? `${visiblePostCount} posts are currently loaded. This may not be the full collection.`
        : "No saved posts are currently visible. Wait for the collection to load, then reopen SaveZero."
      : "Open an Instagram saved-post collection to get started.";

  startButton.disabled = !ready || !confirmAction.checked || busy;
  confirmAction.disabled = !ready || busy;
  pauseButton.hidden = !state || state.status !== "running";
  resumeButton.hidden = !state || state.status !== "paused";
  stopButton.hidden = !busy;
  runCard.hidden = !state;
  activityBar.dataset.active = String(state?.status === "running");
  activityBar.setAttribute(
    "aria-hidden",
    String(!state || !["running", "paused"].includes(state.status))
  );

  if (state) {
    statusChip.textContent = {
      running: "Running",
      paused: "Paused",
      stopped: "Stopped",
      needs_attention: "Review needed",
      completed: "Complete",
      idle: "Ready"
    }[state.status] || "Ready";
    statusChip.dataset.status = state.status;
    runMessage.textContent = state.message || "Ready when you are.";
    removedCount.textContent = String(state.removedCount || 0);
    skippedCount.textContent = String(state.skippedCount || 0);
    activityBar.setAttribute(
      "aria-valuetext",
      state.status === "running" ? "Cleanup is running" : statusChip.textContent
    );
  }
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id || !tab.url) {
    throw new Error("Could not identify the active browser tab.");
  }
  return tab;
}

async function connectToPage() {
  activeTab = await getActiveTab();
  const url = new URL(activeTab.url);
  isSavedPage = url.hostname === "www.instagram.com" && url.pathname.includes("/saved/");

  if (!isSavedPage) {
    pageLabel.textContent = "Instagram saved collection";
    currentState = await readStoredState();
    render();
    return;
  }

  pageLabel.textContent = url.pathname.includes("all-posts")
    ? "All saved posts"
    : "Open collection";

  try {
    await chrome.scripting.executeScript({
      target: { tabId: activeTab.id },
      files: ["content.js"]
    });
    const response = await chrome.tabs.sendMessage(activeTab.id, {
      type: "SAVEZERO_PING",
      tabId: activeTab.id
    });
    currentState = response.state;
    visiblePostCount = response.visiblePostCount;
    showError("");
  } catch (error) {
    isSavedPage = false;
    showError(`Could not connect to this Instagram page: ${error.message}`);
  }
  render();
}

async function readStoredState() {
  const result = await chrome.storage.local.get("savezero.extensionState");
  return result["savezero.extensionState"] || null;
}

async function sendCommand(type) {
  showError("");
  try {
    if (!activeTab?.id) {
      throw new Error("The active tab is no longer available.");
    }
    const response = await chrome.tabs.sendMessage(activeTab.id, {
      type,
      tabId: activeTab.id
    });
    if (response?.error) {
      throw new Error(response.error);
    }
    currentState = response.state;
    render();
  } catch (error) {
    showError(error.message || "SaveZero could not complete that action.");
  }
}

confirmAction.addEventListener("change", render);
themeTrigger.addEventListener("click", () => {
  const isOpen = themeOptionsPanel.hidden;
  themeOptionsPanel.hidden = !isOpen;
  themeTrigger.setAttribute("aria-expanded", String(isOpen));
  if (isOpen) {
    themeOptionsPanel.querySelector('input:checked')?.focus();
  }
});
themeOptions.forEach((option) => option.addEventListener("change", () => {
  const theme = option.value;
  applyTheme(theme);
  void chrome.storage.local.set({ [THEME_STORAGE_KEY]: theme }).catch((error) => {
    showError(`Could not save your theme preference: ${error.message}`);
  });
}));
themeOptionsPanel.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.preventDefault();
    themeOptionsPanel.hidden = true;
    themeTrigger.setAttribute("aria-expanded", "false");
    themeTrigger.focus();
  }
});
document.addEventListener("click", (event) => {
  if (
    !themeOptionsPanel.hidden &&
    !themeOptionsPanel.contains(event.target) &&
    !themeTrigger.contains(event.target)
  ) {
    const focusIsInPanel = themeOptionsPanel.contains(document.activeElement);
    themeOptionsPanel.hidden = true;
    themeTrigger.setAttribute("aria-expanded", "false");
    if (focusIsInPanel) {
      themeTrigger.focus();
    }
  }
});
startButton.addEventListener("click", () => void sendCommand("SAVEZERO_START"));
pauseButton.addEventListener("click", () => void sendCommand("SAVEZERO_PAUSE"));
resumeButton.addEventListener("click", () => void sendCommand("SAVEZERO_RESUME"));
stopButton.addEventListener("click", () => void sendCommand("SAVEZERO_STOP"));

chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName === "local" && changes["savezero.extensionState"]) {
    currentState = changes["savezero.extensionState"].newValue || null;
    render();
  }
  if (areaName === "local" && changes[THEME_STORAGE_KEY]) {
    const savedTheme = changes[THEME_STORAGE_KEY].newValue;
    applyTheme(["light", "dark"].includes(savedTheme) ? savedTheme : "system");
  }
});

void loadTheme().catch((error) => {
  showError(`Could not load your theme preference: ${error.message}`);
});

void connectToPage().catch((error) => {
  showError(error.message || "SaveZero could not read this tab.");
  render();
});
