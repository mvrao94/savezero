"""
SaveZero - Configuration & Dynamic Selectors Module
====================================================

This module manages all runtime settings, environment variable resolution,
and cascading DOM selector heuristics for the SaveZero automation suite.

Key Components:
    - ScraperConfig: Dataclass encapsulating all timing, throttle, and session parameters.
    - Cascading Selectors: Robust, attribute-based XPath and CSS selectors decoupled from
      unstable, minified class names.
    - Anti-Detection Indicators: Keywords used to proactively detect Meta rate-limiting.

Settings can be customized via environment variables, a local `.env` file,
or command-line arguments.
"""

import os
from dataclasses import dataclass
from math import isfinite
from typing import List, Tuple

from dotenv import load_dotenv
from selenium.webdriver.common.by import By

# Load environment variables from local .env file if present
load_dotenv()


def _get_env_float(key: str, default: float) -> float:
    """Safely retrieves a float from environment variables with fallback.

    Args:
        key: The environment variable name.
        default: The default float value if the key is missing or invalid.

    Returns:
        The resolved float value.
    """
    try:
        val = os.getenv(key)
        return float(val) if val is not None else default
    except ValueError as exc:
        raise ValueError(f"Environment variable {key} must be a valid float.") from exc


def _get_env_int(key: str, default: int) -> int:
    """Safely retrieves an integer from environment variables with fallback.

    Args:
        key: The environment variable name.
        default: The default integer value if the key is missing or invalid.

    Returns:
        The resolved integer value.
    """
    try:
        val = os.getenv(key)
        return int(val) if val is not None else default
    except ValueError as exc:
        raise ValueError(f"Environment variable {key} must be a valid integer.") from exc


@dataclass
class ScraperConfig:
    """Runtime configuration container for the SaveZero cleanser engine.

    Attributes:
        INSTAGRAM_USERNAME: The target account's username.
        TARGET_SAVED_URL: The complete URL to the user's saved collection.
        MODE: Execution engine mode ('api' for fast in-browser requests, 'ui' for visual clicks).
        CHROME_USER_DATA_DIR: Filesystem path to the isolated Chrome automation session profile.
        CHROME_PROFILE_NAME: Profile directory name within the user data folder.
        API_MIN_DELAY: Minimum pause (seconds) between consecutive API calls.
        API_MAX_DELAY: Maximum pause (seconds) between consecutive API calls.
        MIN_ACTION_DELAY: Minimum inter-post delay (seconds) in UI mode.
        MAX_ACTION_DELAY: Maximum inter-post delay (seconds) in UI mode.
        MICRO_DELAY_MIN: Minimum pause before/after clicks in UI mode.
        MICRO_DELAY_MAX: Maximum pause before/after clicks in UI mode.
        BATCH_SIZE_BEFORE_PAUSE: Number of posts cleared before taking a micro-breather.
        BATCH_PAUSE_MIN: Minimum duration (seconds) of a micro-breather.
        BATCH_PAUSE_MAX: Maximum duration (seconds) of a micro-breather.
        PAUSE_EVERY_1000_SEC: Rest duration (seconds) after clearing 1,000 posts.
        PAUSE_EVERY_2000_SEC: Rest duration (seconds) after clearing 2,000 posts.
        MAX_POST_RETRIES: Maximum retry attempts for stubborn or transiently failed posts.
        MAX_IDLE_SCROLLS: Maximum consecutive empty scrolls before concluding collection is empty.
        MODAL_TIMEOUT: Explicit wait timeout (seconds) for dialog appearance.
        ELEMENT_TIMEOUT: Explicit wait timeout (seconds) for individual interactive elements.
    """

    # --- Account & Endpoint Targets ---
    INSTAGRAM_USERNAME: str = os.getenv("INSTAGRAM_USERNAME", "your_username")
    TARGET_SAVED_URL: str = os.getenv(
        "TARGET_SAVED_URL",
        f"https://www.instagram.com/{os.getenv('INSTAGRAM_USERNAME', 'your_username')}/saved/all-posts/",
    )

    # --- Engine Mode ---
    # 'api': In-browser asynchronous calls with configured delays
    # 'ui' : Visual modal navigation and clicking with configured delays
    MODE: str = os.getenv("CLEANER_MODE", "api").lower()

    # --- Browser Profile Isolation ---
    # Using an isolated profile prevents locking conflicts with daily Chrome browsers
    CHROME_USER_DATA_DIR: str = os.path.expanduser(
        os.getenv("CHROME_USER_DATA_DIR", r"~/.savezero_session")
    )
    CHROME_PROFILE_NAME: str = os.getenv("CHROME_PROFILE_NAME", "Default")

    # --- Fast API Mode Rate Limits ---
    API_MIN_DELAY: float = _get_env_float("API_MIN_DELAY", 1.2)
    API_MAX_DELAY: float = _get_env_float("API_MAX_DELAY", 2.0)

    # --- Visual UI Mode Rate Limits ---
    MIN_ACTION_DELAY: float = _get_env_float("MIN_ACTION_DELAY", 3.5)
    MAX_ACTION_DELAY: float = _get_env_float("MAX_ACTION_DELAY", 6.0)
    MICRO_DELAY_MIN: float = _get_env_float("MICRO_DELAY_MIN", 0.8)
    MICRO_DELAY_MAX: float = _get_env_float("MICRO_DELAY_MAX", 1.8)

    # --- Micro-Batch Cooldown (Every 40 posts) ---
    BATCH_SIZE_BEFORE_PAUSE: int = _get_env_int("BATCH_SIZE_BEFORE_PAUSE", 40)
    BATCH_PAUSE_MIN: float = _get_env_float("BATCH_PAUSE_MIN", 30.0)
    BATCH_PAUSE_MAX: float = _get_env_float("BATCH_PAUSE_MAX", 60.0)

    # --- Major Tiered Milestone Pauses ---
    # 1,000 posts: 15-minute cooldown
    PAUSE_EVERY_1000_SEC: float = _get_env_float("PAUSE_EVERY_1000_MINUTES", 15.0) * 60.0
    # 2,000 posts: 1-hour cooldown
    PAUSE_EVERY_2000_SEC: float = _get_env_float("PAUSE_EVERY_2000_MINUTES", 60.0) * 60.0

    # --- Bounds & Timeouts ---
    MAX_POST_RETRIES: int = _get_env_int("MAX_POST_RETRIES", 3)
    MAX_IDLE_SCROLLS: int = _get_env_int("MAX_IDLE_SCROLLS", 5)
    MODAL_TIMEOUT: int = _get_env_int("MODAL_TIMEOUT", 10)
    ELEMENT_TIMEOUT: int = _get_env_int("ELEMENT_TIMEOUT", 6)

    def __post_init__(self) -> None:
        """Validate runtime settings before a browser session is started."""
        self.MODE = self.MODE.lower()
        if self.MODE not in {"api", "ui"}:
            raise ValueError("CLEANER_MODE must be either 'api' or 'ui'.")

        nonnegative_values = {
            "API_MIN_DELAY": self.API_MIN_DELAY,
            "API_MAX_DELAY": self.API_MAX_DELAY,
            "MIN_ACTION_DELAY": self.MIN_ACTION_DELAY,
            "MAX_ACTION_DELAY": self.MAX_ACTION_DELAY,
            "MICRO_DELAY_MIN": self.MICRO_DELAY_MIN,
            "MICRO_DELAY_MAX": self.MICRO_DELAY_MAX,
            "BATCH_PAUSE_MIN": self.BATCH_PAUSE_MIN,
            "BATCH_PAUSE_MAX": self.BATCH_PAUSE_MAX,
            "PAUSE_EVERY_1000_SEC": self.PAUSE_EVERY_1000_SEC,
            "PAUSE_EVERY_2000_SEC": self.PAUSE_EVERY_2000_SEC,
        }
        nonfinite_values = [name for name, value in nonnegative_values.items() if not isfinite(value)]
        if nonfinite_values:
            raise ValueError(
                f"Configuration values must be finite: {', '.join(nonfinite_values)}."
            )
        invalid_nonnegative = [name for name, value in nonnegative_values.items() if value < 0]
        if invalid_nonnegative:
            raise ValueError(
                f"Configuration values cannot be negative: {', '.join(invalid_nonnegative)}."
            )

        positive_values = {
            "BATCH_SIZE_BEFORE_PAUSE": self.BATCH_SIZE_BEFORE_PAUSE,
            "MAX_POST_RETRIES": self.MAX_POST_RETRIES,
            "MAX_IDLE_SCROLLS": self.MAX_IDLE_SCROLLS,
            "MODAL_TIMEOUT": self.MODAL_TIMEOUT,
            "ELEMENT_TIMEOUT": self.ELEMENT_TIMEOUT,
        }
        invalid_positive = [name for name, value in positive_values.items() if value <= 0]
        if invalid_positive:
            raise ValueError(
                f"Configuration values must be greater than zero: {', '.join(invalid_positive)}."
            )

        ranges = (
            ("API_MIN_DELAY", self.API_MIN_DELAY, "API_MAX_DELAY", self.API_MAX_DELAY),
            ("MIN_ACTION_DELAY", self.MIN_ACTION_DELAY, "MAX_ACTION_DELAY", self.MAX_ACTION_DELAY),
            ("MICRO_DELAY_MIN", self.MICRO_DELAY_MIN, "MICRO_DELAY_MAX", self.MICRO_DELAY_MAX),
            ("BATCH_PAUSE_MIN", self.BATCH_PAUSE_MIN, "BATCH_PAUSE_MAX", self.BATCH_PAUSE_MAX),
        )
        for lower_name, lower_value, upper_name, upper_value in ranges:
            if lower_value > upper_value:
                raise ValueError(f"{lower_name} cannot be greater than {upper_name}.")


# =============================================================================
# Cascading DOM Selectors
# =============================================================================
# Instagram frequently re-compiles and obfuscates CSS class names (e.g., ._aagw, .x1lliihq).
# To ensure resilience, selectors rely on semantic attributes (href, role, aria-label)
# and structural heuristics arranged in priority cascades.

GRID_POST_SELECTORS: List[Tuple[str, str]] = [
    # 1. Links inside main content matching post or reel shortcode pattern
    (By.XPATH, "//main//a[contains(@href, '/p/') or contains(@href, '/reel/')]"),
    # 2. General anchor attribute matching
    (By.CSS_SELECTOR, "a[href*='/p/'], a[href*='/reel/']"),
    # 3. Article container anchors
    (By.XPATH, "//article//a[contains(@href, '/p/')]"),
]

MODAL_DIALOG_SELECTORS: List[Tuple[str, str]] = [
    # 1. Semantic dialog role
    (By.XPATH, "//div[@role='dialog']"),
    # 2. CSS role selector
    (By.CSS_SELECTOR, "div[role='dialog']"),
    # 3. Top-layer modal overlay with article child
    (By.XPATH, "//div[contains(@style, 'z-index') and descendant::article]"),
]

# Saved / Bookmark toggle button within the open modal dialog:
# When currently SAVED   : aria-label is "Remove", "Saved", or "Unsave"
# When currently UNSAVED : aria-label toggles to "Save"
BOOKMARK_REMOVE_SELECTORS: List[Tuple[str, str]] = [
    # Match current and legacy labels on the button, its icon, or its visible text.
    (
        By.XPATH,
        "//div[@role='dialog']//*[self::button or @role='button']["
        "contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'remove') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'unsave') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'saved') "
        "or .//*[contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'remove') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'unsave') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'saved')] "
        "or contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'remove from saved') "
        "or contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'remove from collection') "
        "or contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'unsave')]",
    ),
    # Legacy icon labels
    (
        By.XPATH,
        "//div[@role='dialog']//button[descendant::*[@aria-label='Remove' or @aria-label='Unsave' or @aria-label='Saved']]",
    ),
    # 2. Any interactive wrapper around the target label
    (
        By.XPATH,
        "//div[@role='dialog']//*[@aria-label='Remove' or @aria-label='Unsave' or @aria-label='Saved']/ancestor-or-self::*[@role='button' or self::button]",
    ),
    # 3. Direct SVG with matching aria-label
    (
        By.XPATH,
        "//div[@role='dialog']//*[local-name()='svg' and (@aria-label='Remove' or @aria-label='Unsave' or @aria-label='Saved')]",
    ),
]

# Verification selector to confirm the post transitioned to unsaved ("Save") state
BOOKMARK_ALREADY_UNSAVED_SELECTORS: List[Tuple[str, str]] = [
    (
        By.XPATH,
        "//div[@role='dialog']//*[self::button or @role='button']["
        "translate(normalize-space(@aria-label), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')='save' "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'save to collection') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'add to saved') "
        "or .//*[translate(normalize-space(@aria-label), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')='save' "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'save to collection') "
        "or contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'add to saved')] "
        "or contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'save to collection') "
        "or contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'add to saved')]",
    ),
    (By.XPATH, "//div[@role='dialog']//button[descendant::*[@aria-label='Save']]"),
    (
        By.XPATH,
        "//div[@role='dialog']//*[@aria-label='Save']/ancestor-or-self::*[@role='button' or self::button]",
    ),
]

# Modal close button fallback selectors (used if Keys.ESCAPE fails)
MODAL_CLOSE_SELECTORS: List[Tuple[str, str]] = [
    (By.XPATH, "//div[@role='dialog']//button[descendant::*[@aria-label='Close']]"),
    (By.XPATH, "//*[@aria-label='Close']/ancestor-or-self::button"),
    (By.CSS_SELECTOR, "svg[aria-label='Close']"),
]

# Text triggers indicating Meta velocity blocks or account challenges
ACTION_BLOCK_INDICATORS: List[str] = [
    "Try Again Later",
    "Action Blocked",
    "We restrict certain activity",
    "Something went wrong",
    "Please wait a few minutes before you try again",
]
