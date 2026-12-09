const startButton = document.querySelector("#start-button");
const resetButton = document.querySelector("#reset-button");
const pauseButton = document.querySelector("#pause-button");
const resumeButton = document.querySelector("#resume-button");
const stopButton = document.querySelector("#stop-button");
const confirmAction = document.querySelector("#confirm-action");
const pageLabel = document.querySelector("#page-label");
const connectionMessage = document.querySelector("#connection-message");
const navigationButton = document.querySelector("#navigation-button");
const runCard = document.querySelector("#run-card");
const statusChip = document.querySelector("#status-chip");
const runMessage = document.querySelector("#run-message");
const removedCount = document.querySelector("#removed-count");
const skippedCount = document.querySelector("#skipped-count");
const activityBar = document.querySelector("#activity-bar");
const errorMessage = document.querySelector("#error-message");
const homeView = document.querySelector("#home-view");
const settingsView = document.querySelector("#settings-view");
const settingsTrigger = document.querySelector("#settings-trigger");
const settingsBackButton = document.querySelector("#settings-back-button");
const themeOptions = document.querySelectorAll('input[name="theme"]');
const speedOptions = document.querySelectorAll('input[name="speed"]');
const notifyOnComplete = document.querySelector("#notify-on-complete");

let activeTab;
let currentState;
let isInstagramPage = false;
let isSavedPage = false;
let visiblePostCount = 0;
let runInAnotherTab = false;
const THEME_STORAGE_KEY = "savezero.theme";
const SPEED_STORAGE_KEY = "savezero.speed";
const NOTIFY_STORAGE_KEY = "savezero.notify";
const INSTAGRAM_ORIGIN = "https://www.instagram.com";
const INSTAGRAM_PERMISSION = `${INSTAGRAM_ORIGIN}/*`;

function getSignedInProfilePath() {
  const isVisible = (element) => element.getClientRects().length > 0;
  const getName = (element) =>
    (element.getAttribute("aria-label") || element.getAttribute("title") || element.textContent || "")
      .trim();
  const navigations = Array.from(document.querySelectorAll('nav, [role="navigation"]'));
  
  const links = navigations.flatMap((navigation) =>
    Array.from(navigation.querySelectorAll('a[href], [role="link"]'))
  );
  
  const candidates = links.flatMap((link) => {
    if (!isVisible(link)) {
      return [];
    }

    const href = link.getAttribute("href");
    if (!href) {
      return [];
    }
    const destination = new URL(href, location.href);
    const match = destination.origin === location.origin &&
      destination.pathname.match(/^\/([^/]+)\/?$/);
    if (!match) {
      return [];
    }

    return [{
      path: `/${match[1]}/`,
      name: getName(link).toLocaleLowerCase(),
      hasImage: Boolean(link.querySelector("img"))
    }];
  });
  
  const profileLink = candidates.find(({ name }) => name === "profile" || name === "your profile") ||
    candidates.find(({ hasImage }) => hasImage);

  return profileLink?.path || null;
}

function isSavedCollectionLocation() {
  return (location.hostname === "www.instagram.com" || location.hostname === "instagram.com") &&
    location.pathname.toLowerCase().includes("/saved/");
}

function isSavedCollectionUrl(value) {
  if (!value) {
    return false;
  }
  const url = new URL(value);
  return (url.hostname === "www.instagram.com" || url.hostname === "instagram.com") &&
    url.pathname.toLowerCase().includes("/saved/");
}

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = !message;
}

function applyTheme(theme) {
  themeOptions.forEach((option) => {
    option.checked = option.value === theme;
  });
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

function applySpeed(speed) {
  speedOptions.forEach((option) => {
    option.checked = option.value === speed;
  });
  
  // Update the description text
  const speedDescElement = document.querySelector('.settings-card[aria-label="Speed settings"] .settings-copy p');
  if (speedDescElement) {
    if (speed === "aggressive") {
      speedDescElement.textContent = "⚠️ Risky - about 2,400/hour";
    } else if (speed === "fast") {
      speedDescElement.textContent = "Faster - about 1,800/hour";
    } else {
      speedDescElement.textContent = "Safest - about 760/hour";
    }
  }
}

async function loadSpeed() {
  const result = await chrome.storage.local.get(SPEED_STORAGE_KEY);
  const savedSpeed = result[SPEED_STORAGE_KEY];
  const speed = ["fast", "aggressive"].includes(savedSpeed) ? savedSpeed : "standard";
  applySpeed(speed);
}

async function loadNotifyPreference() {
  const result = await chrome.storage.local.get(NOTIFY_STORAGE_KEY);
  const savedNotify = result[NOTIFY_STORAGE_KEY];
  notifyOnComplete.checked = savedNotify !== false; // Default to true
}

function openSettings() {
  homeView.hidden = true;
  settingsView.hidden = false;
  document.body.classList.add("settings-open");
  settingsTrigger.setAttribute("aria-expanded", "true");
  settingsBackButton.focus();
}

function closeSettings() {
  settingsView.hidden = true;
  homeView.hidden = false;
  document.body.classList.remove("settings-open");
  settingsTrigger.setAttribute("aria-expanded", "false");
  settingsTrigger.focus();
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
    : busy && !isSavedPage
      ? "A post is open while cleanup runs. Use the controls below to pause or stop."
      : state?.status === "needs_attention" && !isSavedPage
        ? "Review the open Instagram post before trying again."
        : state?.status === "needs_attention" && isSavedPage && visiblePostCount > 0
          ? `${visiblePostCount} post${visiblePostCount === 1 ? ' is' : 's are'} visible. Click "Continue Cleanup" below to process any remaining posts, or refresh Instagram first.`
          : state?.status === "needs_attention" && isSavedPage && visiblePostCount === 0
            ? "Cleanup stopped. Refresh Instagram to confirm the collection is empty, then start a new cleanup if needed."
            : isSavedPage
              ? visiblePostCount > 0
                ? `${visiblePostCount} post${visiblePostCount === 1 ? ' is' : 's are'} currently loaded. This may not be the full collection.`
                : "No saved post links were detected. Wait for the collection to load, then reopen SaveZero."
              : isInstagramPage
                ? "Open Saved in a separate tab. Your current Instagram page will stay open."
                : "Open Instagram Saved in a separate tab. Your current page will stay open.";

  startButton.disabled = !ready || !confirmAction.checked || busy;
  confirmAction.disabled = !ready || busy;
  
  // Show reset button when cleanup is done (completed or needs_attention)
  // Allow reset even if no posts visible (user might want to clear old results)
  const showReset = state && (state.status === "completed" || state.status === "needs_attention");
  startButton.hidden = showReset;
  resetButton.hidden = !showReset;
  resetButton.disabled = false; // Reset is always available when visible
  
  // Smart button text based on context
  if (showReset) {
    const hasProcessedPosts = (state.removedCount > 0 || state.skippedCount > 0);
    const hasVisiblePosts = visiblePostCount > 0;
    
    if (hasVisiblePosts && hasProcessedPosts && state.status === "needs_attention") {
      // Posts visible + already processed some + needs attention = might need to continue
      resetButton.textContent = "Continue Cleanup";
    } else if (hasVisiblePosts) {
      // Posts visible but cleanup done = new batch
      resetButton.textContent = "Start New Cleanup";
    } else {
      // No posts visible = fresh start
      resetButton.textContent = "Start New Cleanup";
    }
  }
  
  // Hide confirmation checkbox when cleanup is running or complete
  confirmAction.parentElement.hidden = busy || (state && state.status === "completed");
  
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
  if (!tab?.id) {
    throw new Error("Could not identify the active browser tab.");
  }
  return tab;
}

async function connectToPage() {
  activeTab = await getActiveTab();
  isInstagramPage = false;
  isSavedPage = false;
  visiblePostCount = 0;
  if (!activeTab.url) {
    pageLabel.textContent = "No saved collection open";
    navigationButton.textContent = "Open Saved in a new tab";
    navigationButton.hidden = false;
    currentState = await readStoredState();
    showError("");
    render();
    return;
  }

  const url = new URL(activeTab.url);
  isInstagramPage = url.hostname === "www.instagram.com" || url.hostname === "instagram.com";
  isSavedPage = isSavedCollectionUrl(activeTab.url);

  if (!isSavedPage) {
    pageLabel.textContent = "No saved collection open";
    navigationButton.textContent = "Open Saved in a new tab";
    navigationButton.hidden = false;
    currentState = await readStoredState();
    showError("");
    render();
    return;
  }

  pageLabel.textContent = url.pathname.includes("all-posts")
    ? "All saved posts"
    : "Saved collection";
  navigationButton.hidden = true;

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
    
    // Auto-clear state if collection is empty and cleanup was completed
    if (visiblePostCount === 0 && currentState && 
        (currentState.status === "completed" || currentState.status === "needs_attention")) {
      // Check if Instagram is showing the empty state
      const [emptyStateCheck] = await chrome.scripting.executeScript({
        target: { tabId: activeTab.id },
        func: () => {
          // Check for Instagram's empty state indicators
          const emptyText = document.body.textContent;
          return emptyText.includes('Start Saving') || 
                 emptyText.includes('No Posts Yet') ||
                 emptyText.includes('Nothing here');
        }
      });
      
      if (emptyStateCheck?.result) {
        // Collection is confirmed empty - auto-clear the old state
        await chrome.storage.local.remove("savezero.extensionState");
        currentState = null;
      }
    }
    
    // Detect current Instagram user and check if user changed
    const [userCheck] = await chrome.scripting.executeScript({
      target: { tabId: activeTab.id },
      func: () => {
        // Check if user is logged in
        const isLoggedOut = document.querySelector('input[name="username"]') !== null ||
                           window.location.pathname.includes('/accounts/login');
        
        if (isLoggedOut) {
          return { username: null, loggedOut: true };
        }
        
        // Try to detect username from page
        const scripts = document.querySelectorAll('script[type="application/ld+json"], script:not([src])');
        for (const script of scripts) {
          try {
            const text = script.textContent;
            if (text.includes('username')) {
              const usernameMatch = text.match(/"username"\s*:\s*"([^"]+)"/);
              if (usernameMatch && usernameMatch[1]) {
                return { username: usernameMatch[1], loggedOut: false };
              }
            }
          } catch (e) {}
        }
        
        if (window._sharedData?.config?.viewer?.username) {
          return { username: window._sharedData.config.viewer.username, loggedOut: false };
        }
        
        return { username: null, loggedOut: false };
      }
    });
    
    const result = userCheck?.result;
    
    if (result?.loggedOut) {
      // User is logged out - clear stored user and uncheck
      confirmAction.checked = false;
      await chrome.storage.local.remove('savezero.lastUser');
    } else if (result?.username) {
      const stored = await chrome.storage.local.get('savezero.lastUser');
      const lastUser = stored['savezero.lastUser'];
      
      if (lastUser && lastUser !== result.username) {
        // Different user detected - uncheck the confirmation
        confirmAction.checked = false;
        await chrome.storage.local.set({ 'savezero.lastUser': result.username });
      } else if (!lastUser) {
        // First time or after logout - save current user and uncheck for safety
        confirmAction.checked = false;
        await chrome.storage.local.set({ 'savezero.lastUser': result.username });
      }
      // If same user and lastUser exists, checkbox stays as is (checked from previous session)
    }
    
    showError("");
  } catch (error) {
    isSavedPage = false;
    showError(`Could not connect to this Instagram page: ${error.message}`);
  }
  render();
}

async function openSavedInNewTab() {
  navigationButton.disabled = true;
  showError("");
  const originalMessage = connectionMessage.textContent;
  connectionMessage.textContent = "Opening Instagram Saved tab...";

  try {
    const hasPermission = await chrome.permissions.contains({
      origins: [INSTAGRAM_PERMISSION]
    });
    
    if (!hasPermission) {
      const permissionTimeout = 5000;
      const permissionPromise = chrome.permissions.request({
        origins: [INSTAGRAM_PERMISSION]
      });
      
      const timeoutPromise = new Promise((resolve) => {
        setTimeout(() => resolve(false), permissionTimeout);
      });
      
      await Promise.race([permissionPromise, timeoutPromise]);
    }

    // Always detect username fresh (don't use cache to avoid shared computer issues)
    const existingTabs = await chrome.tabs.query({ url: "*://www.instagram.com/*" });
    let detectionTabId = null;
    let createdTempTab = false;

    if (existingTabs.length > 0) {
      // Use existing Instagram tab for detection
      detectionTabId = existingTabs[0].id;
    } else {
      // Create a temporary tab for detection
      const tempTab = await chrome.tabs.create({
        url: INSTAGRAM_ORIGIN,
        windowId: activeTab.windowId,
        active: false
      });
      detectionTabId = tempTab.id;
      createdTempTab = true;
      await waitForTabLoad(detectionTabId);
    }

    let profilePath = null;

    try {
      // Try to detect username (and verify user is logged in)
      const [usernameCheck] = await chrome.scripting.executeScript({
        target: { tabId: detectionTabId },
        func: () => {
          // Check if on login page
          if (document.querySelector('input[name="username"]') || 
              window.location.pathname.includes('/accounts/login')) {
            return null; // Not logged in
          }

          // Check script tags for username in JSON data
          const scripts = document.querySelectorAll('script[type="application/ld+json"], script:not([src])');
          for (const script of scripts) {
            try {
              const text = script.textContent;
              if (text.includes('username')) {
                const usernameMatch = text.match(/"username"\s*:\s*"([^"]+)"/);
                if (usernameMatch && usernameMatch[1]) {
                  return '/' + usernameMatch[1] + '/';
                }
              }
            } catch (e) {}
          }
          
          // Check meta tags
          const ogUrl = document.querySelector('meta[property="og:url"]');
          if (ogUrl) {
            const match = ogUrl.content.match(/instagram\.com\/([^/?]+)/);
            if (match && match[1]) {
              return '/' + match[1] + '/';
            }
          }
          
          // Check window._sharedData
          if (window._sharedData?.config?.viewer?.username) {
            return '/' + window._sharedData.config.viewer.username + '/';
          }
          
          // Check current URL if on a profile page
          const path = window.location.pathname;
          const parts = path.split('/').filter(p => p);
          if (parts.length === 1) {
            return '/' + parts[0] + '/';
          }
          
          return null;
        }
      });
      
      profilePath = usernameCheck?.result || null;
    } finally {
      // Clean up temporary tab if we created one
      if (createdTempTab) {
        try {
          await chrome.tabs.remove(detectionTabId);
        } catch (e) {
          // Tab might already be closed, ignore error
        }
      }
    }

    if (!profilePath) {
      // User is logged out - clear stored user and uncheck confirmation
      confirmAction.checked = false;
      await chrome.storage.local.remove('savezero.lastUser');
      throw new Error("You are not logged in to Instagram. Please log in first, then try again.");
    }
    
    // Create or reuse tab for saved posts
    const savedPostsTabs = await chrome.tabs.query({ url: "*://www.instagram.com/*" });
    let savedTab;
    
    // Check if any existing tab is already on saved posts
    for (const tab of savedPostsTabs) {
      if (tab.url && tab.url.includes('/saved/')) {
        savedTab = tab;
        break;
      }
    }
    
    const savedUrl = `${INSTAGRAM_ORIGIN}${profilePath}saved/all-posts/`;
    
    if (savedTab) {
      // Navigate existing saved tab
      await chrome.tabs.update(savedTab.id, { url: savedUrl, active: true });
    } else {
      // Create new tab
      savedTab = await chrome.tabs.create({
        url: savedUrl,
        windowId: activeTab.windowId,
        active: true
      });
    }
    
    await waitForTabLoad(savedTab.id);
    await waitForSavedPage(savedTab.id);
    await chrome.scripting.executeScript({
      target: { tabId: savedTab.id },
      files: ["content.js"]
    });
    
    // Success
    connectionMessage.textContent = "Saved tab opened successfully!";
    setTimeout(() => {
      connectionMessage.textContent = originalMessage;
      navigationButton.disabled = false;
    }, 2000);
  } catch (error) {
    navigationButton.disabled = false;
    connectionMessage.textContent = originalMessage;
    showError(error.message || "SaveZero could not open Instagram Saved.");
  }
}

async function waitForTabLoad(tabId) {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const tab = await chrome.tabs.get(tabId);
    if (tab.status === "complete") {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("Instagram did not finish loading in the new tab.");
}

async function waitForSavedPage(tabId) {
  const deadline = Date.now() + 20000; // Increased to 20 seconds
  while (Date.now() < deadline) {
    try {
      // First check the tab URL directly
      const tab = await chrome.tabs.get(tabId);
      if (tab.url && tab.url.toLowerCase().includes('/saved/')) {
        // URL is correct, now wait for page to be loaded
        if (tab.status === 'complete') {
          return;
        }
      }
      
      // Also try checking via script execution
      const [result] = await chrome.scripting.executeScript({
        target: { tabId },
        func: isSavedCollectionLocation
      });
      if (result?.result) {
        return;
      }
    } catch (error) {
      // Tab might not be ready yet, continue waiting
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  
  // Before throwing error, check one final time
  try {
    const tab = await chrome.tabs.get(tabId);
    if (tab.url && tab.url.toLowerCase().includes('/saved/')) {
      return; // URL is correct even if script didn't confirm
    }
  } catch (e) {}
  
  throw new Error("Instagram did not open the Saved page in the new tab.");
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
    if (type === "SAVEZERO_START") {
      const currentTab = await getActiveTab();
      if (currentTab.id !== activeTab.id) {
        throw new Error("The active tab changed. Reopen SaveZero in the tab you want to clean up.");
      }
      activeTab = currentTab;
      if (!isSavedCollectionUrl(currentTab.url)) {
        await connectToPage();
        throw new Error("Open an Instagram saved-post collection before starting.");
      }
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
settingsTrigger.addEventListener("click", openSettings);
settingsBackButton.addEventListener("click", closeSettings);

themeOptions.forEach((option) => option.addEventListener("change", () => {
  const theme = option.value;
  applyTheme(theme);
  void chrome.storage.local.set({ [THEME_STORAGE_KEY]: theme }).catch((error) => {
    showError(`Could not save your theme preference: ${error.message}`);
  });
}));

speedOptions.forEach((option) => option.addEventListener("change", () => {
  const speed = option.value;
  applySpeed(speed);
  void chrome.storage.local.set({ [SPEED_STORAGE_KEY]: speed }).catch((error) => {
    showError(`Could not save your speed preference: ${error.message}`);
  });
}));

notifyOnComplete.addEventListener("change", () => {
  const notify = notifyOnComplete.checked;
  void chrome.storage.local.set({ [NOTIFY_STORAGE_KEY]: notify }).catch((error) => {
    showError(`Could not save your notification preference: ${error.message}`);
  });
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !settingsView.hidden) {
    event.preventDefault();
    closeSettings();
  }
});
startButton.addEventListener("click", () => void sendCommand("SAVEZERO_START"));
resetButton.addEventListener("click", async () => {
  try {
    showError(""); // Clear any errors
    
    // Check if we should auto-start (button was "Continue Cleanup")
    const shouldAutoStart = resetButton.textContent === "Continue Cleanup";
    
    // Clear the stored state from storage
    await chrome.storage.local.remove("savezero.extensionState");
    
    // Set currentState to null locally - this will hide the cleanup card
    currentState = null;
    
    // Update UI immediately with null state
    render();
    
    // Re-check the confirmation checkbox for safety on shared computers
    const stored = await chrome.storage.local.get('savezero.lastUser');
    const lastUser = stored['savezero.lastUser'];
    
    // Try to detect current user
    if (activeTab?.id && isSavedPage) {
      try {
        const [userCheck] = await chrome.scripting.executeScript({
          target: { tabId: activeTab.id },
          func: () => {
            const scripts = document.querySelectorAll('script[type="application/ld+json"], script:not([src])');
            for (const script of scripts) {
              try {
                const text = script.textContent;
                if (text.includes('username')) {
                  const usernameMatch = text.match(/"username"\s*:\s*"([^"]+)"/);
                  if (usernameMatch && usernameMatch[1]) {
                    return usernameMatch[1];
                  }
                }
              } catch (e) {}
            }
            return null;
          }
        });
        
        const currentUser = userCheck?.result;
        
        // Keep checkbox checked only if same user
        if (currentUser && lastUser && currentUser === lastUser) {
          confirmAction.checked = true;
        } else {
          confirmAction.checked = false;
        }
      } catch (e) {
        confirmAction.checked = false;
      }
    } else {
      confirmAction.checked = false;
    }
    
    // Update UI again with checkbox state
    render();
    
    // If should auto-start and conditions are met, start cleanup
    // The START command will create fresh state automatically
    if (shouldAutoStart && confirmAction.checked && isSavedPage && visiblePostCount > 0) {
      await sendCommand("SAVEZERO_START");
    }
  } catch (error) {
    showError(error.message || "Could not reset cleanup state.");
    render();
  }
});
pauseButton.addEventListener("click", () => void sendCommand("SAVEZERO_PAUSE"));
resumeButton.addEventListener("click", () => void sendCommand("SAVEZERO_RESUME"));
stopButton.addEventListener("click", () => void sendCommand("SAVEZERO_STOP"));
navigationButton.addEventListener("click", (e) => {
  e.preventDefault();
  void openSavedInNewTab();
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (tabId === activeTab?.id && changeInfo.url) {
    void connectToPage().catch((error) => {
      showError(error.message || "SaveZero could not refresh this tab.");
      render();
    });
  }
});

chrome.storage.onChanged.addListener((changes, areaName) => {
  if (areaName === "local" && changes["savezero.extensionState"]) {
    currentState = changes["savezero.extensionState"].newValue || null;
    render();
    
    // Check if run completed or needs attention - send notification
    const newState = changes["savezero.extensionState"].newValue;
    if (newState && (newState.status === "completed" || newState.status === "stopped" || newState.status === "needs_attention")) {
      void chrome.storage.local.get(NOTIFY_STORAGE_KEY).then((result) => {
        const shouldNotify = result[NOTIFY_STORAGE_KEY] !== false;
        if (shouldNotify) {
          chrome.notifications.create({
            type: "basic",
            iconUrl: "icons/icon128.png",
            title: "SaveZero",
            message: newState.status === "completed" 
              ? `Cleanup complete! ${newState.removedCount} posts unsaved.`
              : newState.status === "stopped"
              ? `Cleanup stopped. ${newState.removedCount} posts unsaved.`
              : `Attention needed: ${newState.message}`,
            priority: 1
          });
        }
      });
    }
  }
  if (areaName === "local" && changes[THEME_STORAGE_KEY]) {
    const savedTheme = changes[THEME_STORAGE_KEY].newValue;
    applyTheme(["light", "dark"].includes(savedTheme) ? savedTheme : "system");
  }
});

void loadTheme().catch((error) => {
  showError(`Could not load your theme preference: ${error.message}`);
});

void loadSpeed().catch((error) => {
  showError(`Could not load your speed preference: ${error.message}`);
});

void loadNotifyPreference().catch((error) => {
  showError(`Could not load your notification preference: ${error.message}`);
});

void connectToPage().catch((error) => {
  showError(error.message || "SaveZero could not read this tab.");
  render();
});
