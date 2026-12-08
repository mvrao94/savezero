# Chrome Extension Installation Guide

## Install the Updated SaveZero Extension

### Step 1: Enable Developer Mode
1. Open Chrome
2. Go to `chrome://extensions/`
3. Toggle **"Developer mode"** in the top right

### Step 2: Remove Old Extension (Optional but Recommended)
1. Find **"SaveZero"** in the extensions list
2. Click the **remove** (trash icon) button
3. Confirm removal

### Step 3: Install the Updated Extension
1. Click **"Load unpacked"** button (top left)
2. Navigate to: `D:\Learning\savezero\extension`
3. Select the `extension` folder
4. Click **"Select Folder"**

### Step 4: Verify Installation
You should see:
- ✅ Extension loads without errors
- ✅ "SaveZero" appears in your extensions list
- ✅ Extension icon is visible in Chrome toolbar

### Step 5: Test the Updated Feature
1. Open Instagram in Chrome
2. Click the SaveZero extension icon
3. Click **"Open Saved in a new tab"**
4. The extension should now:
   - Try to reuse existing Instagram tabs
   - Retry profile path lookup if needed
   - Handle timing issues gracefully

## Troubleshooting

**Extension doesn't load?**
- Check that the folder path is correct: `D:\Learning\savezero\extension`
- Make sure you selected the folder, not individual files

**Still having issues?**
- Reload the page: Click the refresh icon on the extension
- Check Chrome console: `chrome://extensions/` → Click "Inspect views: popup.html" → Console tab

## What Changed
This updated version fixes the "Open Saved" timing issue with:
- Retry logic for profile path detection
- Better handling of existing Instagram tabs
- Exponential backoff for robust timing
