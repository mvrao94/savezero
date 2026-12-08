const startButton = document.querySelector("#start-button");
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

let activeTab;
let currentState;
let isInstagramPage = false;
let isSavedPage = false;
let visiblePostCount = 0;
let runInAnotherTab = false;
const THEME_STORAGE_KEY = "savezero.theme";
const INSTAGRAM_ORIGIN = "https://www.instagram.com";
const INSTAGRAM_PERMISSION = `${INSTAGRAM_ORIGIN}/*`;

function getSignedInProfilePath() {
  console.log("getSignedInProfilePath called");
  const isVisible = (element) => element.getClientRects().length > 0;
  const getName = (element) =>
    (element.getAttribute("aria-label") || element.getAttribute("title") || element.textContent || "")
      .trim();
  const navigations = Array.from(document.querySelectorAll('nav, [role="navigation"]'));
  console.log("Found", navigations.length, "navigation elements");
  
  const links = navigations.flatMap((navigation) =>
    Array.from(navigation.querySelectorAll('a[href], [role="link"]'))
  );
  console.log("Found", links.length, "links in navigation");
  
  const reservedPaths = new Set([
    "about",
    "accounts",
    "blog",
    "direct",
    "explore",
    "legal",
    "p",
    "reels",
    "saved",
    "stories",
    "tv"
  ]);
  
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
    if (!match || reservedPaths.has(match[1].toLowerCase())) {
      return [];
    }

    return [{
      path: `/${match[1]}/`,
      name: getName(link).toLocaleLowerCase(),
      hasImage: Boolean(link.querySelector("img"))
    }];
  });
  
  console.log("Candidates:", candidates);
  const profileLink = candidates.find(({ name }) => name === "profile" || name === "your profile") ||
    candidates.find(({ hasImage }) => hasImage);

  console.log("Profile link found:", profileLink?.path || null);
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
        : isSavedPage
          ? visiblePostCount > 0
            ? `${visiblePostCount} posts are currently loaded. This may not be the full collection.`
            : "No saved post links were detected. Wait for the collection to load, then reopen SaveZero."
          : isInstagramPage
            ? "Open Saved in a separate tab. Your current Instagram page will stay open."
            : "Open Instagram Saved in a separate tab. Your current page will stay open.";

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
    showError("");
  } catch (error) {
    isSavedPage = false;
    showError(`Could not connect to this Instagram page: ${error.message}`);
  }
  render();
}

async function openSavedInNewTab() {
  console.log("openSavedInNewTab called");
  navigationButton.disabled = true;
  showError("");
  console.log("Updating connection message");
  connectionMessage.textContent = "Opening Instagram Saved tab...";
  console.log("Attempting to open tab...");

  try {
    console.log("Checking permissions...");
    // First, check if we already have Instagram access
    const hasPermission = await chrome.permissions.contains({
      origins: [INSTAGRAM_PERMISSION]
    });
    console.log("Has permission:", hasPermission);
    
    if (!hasPermission) {
      console.log("Requesting permission...");
      // Request permission with timeout
      let permissionGranted = false;
      const permissionTimeout = 5000;
      const permissionPromise = chrome.permissions.request({
        origins: [INSTAGRAM_PERMISSION]
      });
      
      const timeoutPromise = new Promise((resolve) => {
        setTimeout(() => resolve(false), permissionTimeout);
      });
      
      permissionGranted = await Promise.race([permissionPromise, timeoutPromise]);
      console.log("Permission granted:", permissionGranted);
      
      if (!permissionGranted) {
        // Try to proceed anyway - maybe permission was already granted
        console.log("Permission request timed out, proceeding anyway");
      }
    }

    // Try to reuse existing Instagram tab if possible
    console.log("Querying existing tabs...");
    const existingTabs = await chrome.tabs.query({ url: "*://www.instagram.com/*" });
    console.log("Existing tabs:", existingTabs.length);
    let savedTab;
    let profileTabId = activeTab.id;

    if (existingTabs.length > 0) {
      // Find a tab that's already at Instagram
      profileTabId = existingTabs[0].id;
      console.log("Reusing tab:", profileTabId);
      
      // Check if it's already on a saved page
      const [isSavedResult] = await chrome.scripting.executeScript({
        target: { tabId: profileTabId },
        func: isSavedCollectionLocation
      });
      
      if (isSavedResult?.result) {
        savedTab = existingTabs[0];
      } else {
        // Navigate to profile first to get the path
        await chrome.tabs.update(profileTabId, { url: INSTAGRAM_ORIGIN });
        await waitForTabLoad(profileTabId);
      }
    }

    if (!savedTab) {
      // Create new tab if needed
      savedTab = await chrome.tabs.create({
        url: INSTAGRAM_ORIGIN,
        windowId: activeTab.windowId,
        active: false
      });
      if (!savedTab?.id) {
        throw new Error("Could not create an Instagram tab.");
      }
      profileTabId = savedTab.id;
      await waitForTabLoad(profileTabId);
    }

    // Inject getSignedInProfilePath into the Instagram tab
    console.log("Injecting profile path function...");
    const injectionResult = await chrome.scripting.executeScript({
      target: { tabId: profileTabId },
      func: () => {
        window.__getSavedZeroProfilePath = function() {
          console.log("getSignedInProfilePath called in Instagram tab");
          const isVisible = (element) => element.getClientRects().length > 0;
          const getName = (element) =>
            (element.getAttribute("aria-label") || element.getAttribute("title") || element.textContent || "")
              .trim();
          const navigations = Array.from(document.querySelectorAll('nav, [role="navigation"]'));
          console.log("Found", navigations.length, "navigation elements");
          
          const links = navigations.flatMap((navigation) =>
            Array.from(navigation.querySelectorAll('a[href], [role="link"]'))
          );
          console.log("Found", links.length, "links in navigation");
          
          const reservedPaths = new Set([
            "about", "accounts", "blog", "direct", "explore", "legal",
            "p", "reels", "saved", "stories", "tv"
          ]);
          const candidates = links.flatMap((link) => {
            if (!isVisible(link)) return [];
            const href = link.getAttribute("href");
            if (!href) return [];
            const destination = new URL(href, location.href);
            const match = destination.origin === location.origin &&
              destination.pathname.match(/^\/([^/]+)\/?$/);
            if (!match || reservedPaths.has(match[1].toLowerCase())) return [];
            return [{
              path: `/${match[1]}/`,
              name: getName(link).toLocaleLowerCase(),
              hasImage: Boolean(link.querySelector("img"))
            }];
          });
          
          console.log("Candidates:", candidates);
          return candidates.find(({ name }) => name === "profile" || name === "your profile") ||
            candidates.find(({ hasImage }) => hasImage)?.path || null;
        };
        return window.__getSavedZeroProfilePath ? "injected" : "failed";
      }
    });
    console.log("Injection result:", injectionResult);
    
    // Test the injection immediately
    const [testResult] = await chrome.scripting.executeScript({
      target: { tabId: profileTabId },
      func: () => {
        console.log("Testing injected function...");
        return window.__getSavedZeroProfilePath?.();
      }
    });
    console.log("Test of injected function:", testResult);
    
    // Get profile path - try multiple strategies
    console.log("Getting profile path...");
    
    // Strategy 1: Check meta tags and page data
    const [metaCheck] = await chrome.scripting.executeScript({
      target: { tabId: profileTabId },
      func: () => {
        // Try multiple methods to find the username
        
        // Method 1: Check all script tags for JSON data
        const scripts = document.querySelectorAll('script[type="application/ld+json"], script:not([src])');
        for (const script of scripts) {
          try {
            const text = script.textContent;
            if (text.includes('username')) {
              const usernameMatch = text.match(/"username"\s*:\s*"([^"]+)"/);
              if (usernameMatch && usernameMatch[1]) {
                const username = usernameMatch[1];
                if (!['about', 'accounts', 'blog', 'direct', 'explore', 'p', 'reels', 'saved', 'stories', 'tv'].includes(username.toLowerCase())) {
                  return '/' + username + '/';
                }
              }
            }
          } catch (e) {}
        }
        
        // Method 2: Check meta tags
        const ogUrl = document.querySelector('meta[property="og:url"]');
        if (ogUrl) {
          const match = ogUrl.content.match(/instagram\.com\/([^/?]+)/);
          if (match && match[1] && !['about', 'accounts', 'blog', 'direct', 'explore', 'p', 'reels', 'saved', 'stories', 'tv'].includes(match[1].toLowerCase())) {
            return '/' + match[1] + '/';
          }
        }
        
        // Method 3: Try window._sharedData or similar
        if (window._sharedData?.config?.viewer?.username) {
          return '/' + window._sharedData.config.viewer.username + '/';
        }
        
        // Method 4: Look for profile link with specific text or image
        const links = document.querySelectorAll('a[href^="/"]');
        for (const link of links) {
          const href = link.getAttribute('href');
          const match = href?.match(/^\/([^/?]+)\/?$/);
          if (match && match[1]) {
            const path = match[1];
            if (!['about', 'accounts', 'blog', 'direct', 'explore', 'p', 'reels', 'saved', 'stories', 'tv'].includes(path.toLowerCase())) {
              // Check if this link looks like a profile link (has an image or specific aria-label)
              const ariaLabel = link.getAttribute('aria-label')?.toLowerCase() || '';
              const hasImage = link.querySelector('img');
              if (ariaLabel.includes('profile') || (hasImage && link.closest('nav, [role="navigation"]'))) {
                return '/' + path + '/';
              }
            }
          }
        }
        
        return null;
      }
    });
    console.log("Meta check result:", metaCheck);
    
    let profilePath = metaCheck?.result || null;
    
    // Strategy 2: Check if we're already on the profile page
    if (!profilePath) {
      const [urlCheck] = await chrome.scripting.executeScript({
        target: { tabId: profileTabId },
        func: () => {
          const path = window.location.pathname;
          const parts = path.split('/').filter(p => p);
          if (parts.length === 1 && !['about', 'accounts', 'blog', 'direct', 'explore', 'p', 'reels', 'saved', 'stories', 'tv'].includes(parts[0])) {
            return '/' + parts[0] + '/';
          }
          return null;
        }
      });
      console.log("Direct URL check result:", urlCheck);
      profilePath = urlCheck?.result || null;
    }
    
    // Strategy 3: If that didn't work, try to find it in the DOM
    if (!profilePath) {
      console.log("Trying DOM-based profile detection...");
      const [domCheck] = await chrome.scripting.executeScript({
        target: { tabId: profileTabId },
        func: () => {
          const navs = document.querySelectorAll('nav, [role="navigation"]');
          for (const nav of navs) {
            const links = nav.querySelectorAll('a[href]');
            for (const link of links) {
              try {
                const url = new URL(link.href, window.location.href);
                const match = url.pathname.match(/^\/([^/]+)\/?$/);
                if (match && !['about', 'accounts', 'blog', 'direct', 'explore', 'p', 'reels', 'saved', 'stories', 'tv'].includes(match[1].toLowerCase())) {
                  return '/' + match[1] + '/';
                }
              } catch (e) {}
            }
          }
          return null;
        }
      });
      profilePath = domCheck?.result || null;
      console.log("DOM check result:", profilePath);
    }
    
    // Navigate to saved posts
    console.log("Navigating to saved posts...");
    let savedUrl;
    if (!profilePath) {
      console.log("No profile path found, using direct fallback...");
      // Direct fallback - just go to /saved/all-posts/
      savedUrl = `${INSTAGRAM_ORIGIN}/saved/all-posts/`;
    } else {
      console.log("Using profile path:", profilePath);
      savedUrl = `${INSTAGRAM_ORIGIN}${profilePath}saved/all-posts/`;
    }
    console.log("Final saved URL:", savedUrl);
    await chrome.tabs.update(savedTab.id, { url: savedUrl });
    
    await waitForTabLoad(savedTab.id);
    await waitForSavedPage(savedTab.id);
    await chrome.scripting.executeScript({
      target: { tabId: savedTab.id },
      files: ["content.js"]
    });
    await chrome.tabs.update(savedTab.id, { active: true });
  } catch (error) {
    console.error("Error in openSavedInNewTab:", error);
    navigationButton.disabled = false;
    showError(error.message || "SaveZero could not open Instagram Saved.");
  }
}

// Retry version with exponential backoff
async function waitForSignedInProfilePathWithRetry(tabId) {
  let lastProfilePath = null;
  const maxRetries = 8;
  const baseDelay = 250;

  for (let attempt = 0; attempt < maxRetries; attempt++) {
    try {
      console.log(`Profile path attempt ${attempt + 1}/${maxRetries}...`);
      const [profileResult] = await chrome.scripting.executeScript({
        target: { tabId },
        func: () => window.__getSavedZeroProfilePath?.()
      });
      console.log("Profile result:", profileResult);
      
      if (profileResult?.result) {
        console.log("Found profile path:", profileResult.result);
        // Check if path is different from last time (to avoid stale cached data)
        if (profileResult.result !== lastProfilePath) {
          lastProfilePath = profileResult.result;
          // Verify the path looks valid (not empty, not just /)
          if (profileResult.result && profileResult.result.length > 1) {
            console.log("Returning profile path:", profileResult.result);
            return profileResult.result;
          }
        } else {
          console.log("Same path as before, continuing...");
        }
      } else {
        console.log("No profile path found this attempt");
      }
    } catch (error) {
      // Log but continue retrying
      console.warn(`Profile path attempt ${attempt + 1} failed:`, error);
    }

    // Exponential backoff: 250ms, 500ms, 1000ms, etc.
    const delay = baseDelay * Math.pow(2, attempt);
    console.log(`Waiting ${delay}ms before next attempt...`);
    await new Promise((resolve) => setTimeout(resolve, delay));
  }

  throw new Error(
    "Could not find your Instagram profile link. Sign in to Instagram, wait for the page to finish loading, and try again."
  );
}

async function waitForSignedInProfilePath(tabId) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    const [profileResult] = await chrome.scripting.executeScript({
      target: { tabId },
      func: getSignedInProfilePath
    });
    if (profileResult?.result) {
      return profileResult.result;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(
    "Could not find your Instagram profile link. Sign in to Instagram, wait for the page to finish loading, and try again."
  );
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
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    const [result] = await chrome.scripting.executeScript({
      target: { tabId },
      func: isSavedCollectionLocation
    });
    if (result?.result) {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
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
    if (type === "SAVEZERO_START") {
      confirmAction.checked = false;
    }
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
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !settingsView.hidden) {
    event.preventDefault();
    closeSettings();
  }
});
startButton.addEventListener("click", () => void sendCommand("SAVEZERO_START"));
pauseButton.addEventListener("click", () => void sendCommand("SAVEZERO_PAUSE"));
resumeButton.addEventListener("click", () => void sendCommand("SAVEZERO_RESUME"));
stopButton.addEventListener("click", () => void sendCommand("SAVEZERO_STOP"));
navigationButton.addEventListener("click", () => void openSavedInNewTab());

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
