"""
SaveZero - Automated Saved Collection Cleanser
==============================================

A self-healing Python automation tool designed to programmatically traverse and unsave
large Instagram saved collections while pacing requests and detecting common browser
or action-block failures. It cannot guarantee that Instagram will not restrict an account.

Architecture:
    1. Dynamic Selector Resolution:
       Bypasses fragile, obfuscated CSS classes by utilizing relative XPaths, semantic ARIA
       attributes, and self-healing selector priority caching.
    2. Dual Execution Engines:
       - In-Browser API Mode (Default): Replays Instagram's web GraphQL unsave request
         through the authenticated browser session, with configured delays and cooldowns.
       - Visual UI Mode: Full DOM traversal, modal lifecycle validation, and simulated clicks.
    3. Tiered Milestone Throttling:
       - Micro-breathers: Randomized 30s to 60s pauses every 40 posts.
       - Hourly rest: 15-minute cooldown every 1,000 posts.
       - Multi-hour rest: 1-hour cooldown every 2,000 posts.
    4. Self-Healing Browser Recovery:
       Automatically catches dropped DevTools connections, system sleep interruptions, or
       renderer crashes, relaunching Chrome and seamlessly resuming without losing progress.

Usage:
    # Direct execution after installing the package dependencies:
    python cleaner.py

    # Override options via CLI:
    python cleaner.py --username your_username --mode api
"""

import argparse
import base64
import binascii
import json
import logging
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, urlparse

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from config import (
    ACTION_BLOCK_INDICATORS,
    BOOKMARK_ALREADY_UNSAVED_SELECTORS,
    BOOKMARK_REMOVE_SELECTORS,
    GRID_POST_SELECTORS,
    MODAL_CLOSE_SELECTORS,
    MODAL_DIALOG_SELECTORS,
    ScraperConfig,
)

# -----------------------------------------------------------------------------
# Structured Logging Setup
# -----------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("instagram_cleaner.log", mode="a", encoding="utf-8"),
    ],
)
logger = logging.getLogger("SaveZero")


class ActionBlockedException(Exception):
    """Raised when Instagram serves an action block, rate-limit, or challenge dialog."""

    pass


class SelectorEngine:
    """Self-healing DOM selector manager with dynamic caching.

    Instead of querying every fallback selector sequentially on every post, the
    SelectorEngine caches the most recently successful selector for each element
    category and tries it first in subsequent iterations, minimizing DOM overhead.

    Attributes:
        cached_selectors: Dictionary mapping category names to their last successful
            (By, selector_string) tuple.
    """

    def __init__(self) -> None:
        """Initializes an empty selector cache."""
        self.cached_selectors: Dict[str, Tuple[str, str]] = {}

    def find_element(
        self,
        driver_or_parent: Any,
        selectors: List[Tuple[str, str]],
        category_name: str,
        timeout: int = 5,
    ) -> Optional[WebElement]:
        """Resolves an element by testing candidate selectors in prioritized order.

        Prioritizes the cached winner from previous successful queries, updating the
        cache whenever a new working selector is discovered.

        Args:
            driver_or_parent: WebDriver instance or parent WebElement.
            selectors: Ordered list of (By, selector_string) candidate tuples.
            category_name: Identifier for the element role (e.g. 'bookmark_remove').
            timeout: Maximum seconds to wait for presence of each candidate.

        Returns:
            The resolved WebElement if visible and found; None if all candidates fail.
        """
        # Place the cached winner at the head of the evaluation list
        candidate_list = list(selectors)
        if category_name in self.cached_selectors:
            cached = self.cached_selectors[category_name]
            if cached in candidate_list:
                candidate_list.remove(cached)
                candidate_list.insert(0, cached)

        wait = WebDriverWait(driver_or_parent, timeout)

        for by_type, selector_str in candidate_list:
            try:
                element = wait.until(EC.presence_of_element_located((by_type, selector_str)))
                if element and element.is_displayed():
                    self.cached_selectors[category_name] = (by_type, selector_str)
                    return element
            except (TimeoutException, NoSuchElementException, StaleElementReferenceException):
                continue

        logger.debug(f"Selector resolution exhausted for category '{category_name}'.")
        return None

    def find_all_elements(
        self,
        driver_or_parent: Any,
        selectors: List[Tuple[str, str]],
    ) -> List[WebElement]:
        """Finds all matching elements across a selector cascade.

        Args:
            driver_or_parent: WebDriver instance or parent WebElement.
            selectors: Ordered list of (By, selector_string) candidate tuples.

        Returns:
            A list of WebElements matching the first valid selector in the cascade.
        """
        for by_type, selector_str in selectors:
            try:
                elements = driver_or_parent.find_elements(by_type, selector_str)
                if elements:
                    return elements
            except (NoSuchElementException, StaleElementReferenceException):
                continue
        return []


class SaveZeroCleanser:
    """Main orchestration controller for traversing and unsaving Instagram posts.

    Attributes:
        config: ScraperConfig dataclass holding runtime options and rate limits.
        driver: Active Selenium Chrome WebDriver instance.
        selector_engine: SelectorEngine instance managing dynamic fallback locators.
        processed_shortcodes: Set tracking visited post shortcodes to prevent re-processing.
        cleared_count: Total posts successfully unsaved in the current session.
        skipped_count: Total posts skipped (already unsaved or deleted).
        failed_count: Total posts that failed after maximum retry attempts.
    """

    def __init__(self, config: Optional[ScraperConfig] = None) -> None:
        """Initializes cleanser state, metrics, and selector engine.

        Args:
            config: Optional custom ScraperConfig. If omitted, uses default ScraperConfig.
        """
        self.config: ScraperConfig = config or ScraperConfig()
        self.driver: Optional[webdriver.Chrome] = None
        self.selector_engine: SelectorEngine = SelectorEngine()
        self.processed_shortcodes: Set[str] = set()
        self.attempt_counts: Dict[str, int] = {}
        self.cleared_count: int = 0
        self.skipped_count: int = 0
        self.failed_count: int = 0
        self._graphql_cache_path: Path = Path.home() / ".savezero_graphql_cache.json"
        self._captured_unsave_template: Optional[Dict[str, Any]] = None
        self._consecutive_template_failures: int = 0
        self._recaptured_on_failure: bool = False
        self._api_template_verified: bool = False
        self._load_graphql_cache()

    # -------------------------------------------------------------------------
    # Driver Lifecycle & Anti-Fingerprinting
    # -------------------------------------------------------------------------
    def init_driver(self, use_user_profile: bool = True) -> webdriver.Chrome:
        """Configures and launches Chrome with stealth flags and session persistence.

        Includes flags to prevent Chrome from background-throttling or discarding tabs
        during long-running automated runs. Patches navigator.webdriver via CDP.

        Args:
            use_user_profile: If True, uses the dedicated automation profile directory
                to retain cookies and 2FA authentication state across runs.

        Returns:
            An active, configured webdriver.Chrome instance.
        """
        logger.info("Initializing Selenium WebDriver...")
        service = Service(ChromeDriverManager().install())

        def build_options(user_dir: Optional[str], profile_name: Optional[str]) -> Options:
            opts = Options()
            # Disable automation detection banners and flags
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_argument("--start-maximized")
            opts.add_argument("--disable-infobars")
            opts.add_argument("--disable-notifications")

            # Prevent Windows power saving and Chrome memory-saver from killing background DevTools
            opts.add_argument("--disable-background-timer-throttling")
            opts.add_argument("--disable-backgrounding-occluded-windows")
            opts.add_argument("--disable-renderer-backgrounding")
            opts.add_argument("--disable-features=CalculateNativeWinOcclusion")
            opts.add_argument("--disable-hang-monitor")

            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_experimental_option("useAutomationExtension", False)

            if user_dir:
                opts.add_argument(f"--user-data-dir={user_dir}")
                if profile_name:
                    opts.add_argument(f"--profile-directory={profile_name}")
            return opts

        # Launch using dedicated automation profile
        if use_user_profile and self.config.CHROME_USER_DATA_DIR:
            os.makedirs(self.config.CHROME_USER_DATA_DIR, exist_ok=True)
            logger.info(f"Using Chrome automation profile: {self.config.CHROME_USER_DATA_DIR}")
            options = build_options(
                self.config.CHROME_USER_DATA_DIR, self.config.CHROME_PROFILE_NAME
            )
            self.driver = webdriver.Chrome(service=service, options=options)
        else:
            options = build_options(None, None)
            self.driver = webdriver.Chrome(service=service, options=options)

        # Remove navigator.webdriver attribute via Chrome DevTools Protocol (CDP)
        self.driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": """
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                """},
        )
        return self.driver

    # -------------------------------------------------------------------------
    # Rate Limiting & Cooldown Management
    # -------------------------------------------------------------------------
    def jitter_sleep(self, min_sec: float, max_sec: float, context: str = "") -> None:
        """Sleeps for a randomized duration to evade behavioral fingerprinting.

        Args:
            min_sec: Lower bound of sleep interval.
            max_sec: Upper bound of sleep interval.
            context: Informative label describing the action being paced.
        """
        duration = round(random.uniform(min_sec, max_sec), 2)
        if context:
            logger.debug(f"Pacing delay ({context}): {duration}s")
        time.sleep(duration)

    def action_cooldown(self) -> None:
        """Applies standard randomized inter-action delay in UI mode."""
        self.jitter_sleep(
            self.config.MIN_ACTION_DELAY,
            self.config.MAX_ACTION_DELAY,
            context="Inter-action Throttle",
        )

    def countdown_sleep(self, total_seconds: float, label: str) -> None:
        """Sleeps with periodic countdown logging so the console stays active and informative.

        Args:
            total_seconds: Total sleep duration in seconds.
            label: Descriptive name for the cooldown milestone.
        """
        end_time = time.time() + total_seconds
        while True:
            remaining = end_time - time.time()
            if remaining <= 0:
                break
            rem_min = int(remaining // 60)
            rem_sec = int(remaining % 60)
            if remaining > 60:
                logger.info(
                    f"[{label}] Cooling down... {rem_min}m {rem_sec}s remaining until resume."
                )
                time.sleep(min(60, remaining))
            else:
                logger.info(f"[{label}] Resuming in {int(remaining)}s...")
                time.sleep(remaining)
                break
        logger.info(f"[{label}] Rest interval complete! Resuming work...")

    def check_batch_pause(self) -> None:
        """Enforces tiered cooldown pauses to safeguard the account from Meta rate limits.

        Tier 1 (Multi-Hour): Every 2,000 posts -> 1 hour rest.
        Tier 2 (Hourly):     Every 1,000 posts -> 15 minutes rest.
        Tier 3 (Velocity):   Every 40 posts    -> Randomized 30s to 60s micro-breather.
        """
        if self.cleared_count <= 0:
            return

        # 2,000-post milestone: 1-hour rest
        if self.cleared_count % 2000 == 0:
            logger.info("=" * 60)
            logger.info(f"[MILESTONE: {self.cleared_count} POSTS CLEARED]")
            logger.info("Resting for 1 HOUR to completely reset Instagram velocity limits...")
            logger.info("=" * 60)
            self.countdown_sleep(self.config.PAUSE_EVERY_2000_SEC, "1-Hour Milestone Rest")
            return

        # 1,000-post milestone: 15-minute rest
        if self.cleared_count % 1000 == 0:
            logger.info("=" * 60)
            logger.info(f"[MILESTONE: {self.cleared_count} POSTS CLEARED]")
            logger.info("Resting for 15 MINUTES to safeguard your account against action limits...")
            logger.info("=" * 60)
            self.countdown_sleep(self.config.PAUSE_EVERY_1000_SEC, "15-Minute Milestone Rest")
            return

        # Micro-batch breather: every 40 posts (randomized 30s to 60s)
        if self.cleared_count % self.config.BATCH_SIZE_BEFORE_PAUSE == 0:
            pause_time = round(
                random.uniform(self.config.BATCH_PAUSE_MIN, self.config.BATCH_PAUSE_MAX), 1
            )
            logger.info(
                f"[Batch Rest] Cleared {self.cleared_count} posts. "
                f"Taking a quick breather of {pause_time}s..."
            )
            time.sleep(pause_time)

    # -------------------------------------------------------------------------
    # State Inspection & Action Block Detection
    # -------------------------------------------------------------------------
    def detect_action_block(self) -> None:
        """Scans page source for known Meta rate-limit, challenge, or action block warnings.

        Raises:
            ActionBlockedException: If any action-block keyword signature is detected.
        """
        try:
            page_text = self.driver.page_source.lower()
            for indicator in ACTION_BLOCK_INDICATORS:
                if indicator.lower() in page_text:
                    raise ActionBlockedException(
                        f"Instagram Action Block detected containing text: '{indicator}'"
                    )
        except ActionBlockedException:
            raise
        except Exception as e:
            logger.debug(f"Action block scan error (non-fatal): {e}")

    def safe_click(self, element: WebElement, description: str = "element") -> None:
        """Clicks an element, automatically falling back to JavaScript click if intercepted.

        Args:
            element: The WebElement to click.
            description: Human-readable name of the element for diagnostic logging.
        """
        try:
            self.driver.execute_script(
                "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});",
                element,
            )
            self.jitter_sleep(0.3, 0.6)
            element.click()
        except ElementClickInterceptedException:
            logger.warning(f"Click intercepted on {description}; executing JS click fallback.")
            self.driver.execute_script("arguments[0].click();", element)
        except StaleElementReferenceException:
            raise

    # -------------------------------------------------------------------------
    # UI Mode: Modal Lifecycle Management
    # -------------------------------------------------------------------------
    def wait_for_modal_open(self) -> WebElement:
        """Verifies that the post detail modal dialog has fully mounted in the DOM.

        Returns:
            The resolved dialog WebElement.

        Raises:
            TimeoutException: If the modal does not mount within MODAL_TIMEOUT.
        """
        modal = self.selector_engine.find_element(
            self.driver,
            MODAL_DIALOG_SELECTORS,
            category_name="modal_dialog",
            timeout=self.config.MODAL_TIMEOUT,
        )
        if not modal:
            raise TimeoutException("Post modal dialog did not mount within expected timeout.")
        return modal

    def close_modal(self) -> bool:
        """Dismisses the open modal cleanly, verifying its disappearance from the DOM.

        Priority 1: Dispatches Keys.ESCAPE to the active element (least DOM-fragile).
        Priority 2: Locates and clicks the modal close button.
        Priority 3: Falls back to history back navigation.

        Returns:
            True if the modal was successfully dismissed; False otherwise.
        """
        try:
            active_el = self.driver.switch_to.active_element
            active_el.send_keys(Keys.ESCAPE)
            self.jitter_sleep(self.config.MICRO_DELAY_MIN, self.config.MICRO_DELAY_MAX)

            if not self.is_modal_present():
                return True

            close_btn = self.selector_engine.find_element(
                self.driver,
                MODAL_CLOSE_SELECTORS,
                category_name="modal_close",
                timeout=2,
            )
            if close_btn:
                self.safe_click(close_btn, description="Modal Close Button")

            WebDriverWait(self.driver, 4).until(lambda _: not self.is_modal_present())
            return True
        except Exception as e:
            logger.warning(f"Modal close issue: {e}. Executing fallback history back.")
            try:
                if "/p/" in self.driver.current_url:
                    self.driver.back()
                    self.jitter_sleep(1.5, 2.5)
            except Exception as fallback_error:
                logger.debug("History-back modal fallback failed: %s", fallback_error)
            return not self.is_modal_present()

    def is_modal_present(self) -> bool:
        """Checks whether any modal dialog currently exists and is displayed in the DOM.

        Returns:
            True if an active modal dialog is present; False otherwise.
        """
        for by_type, selector in MODAL_DIALOG_SELECTORS:
            elements = self.driver.find_elements(by_type, selector)
            if any(el.is_displayed() for el in elements):
                return True
        return False

    def process_post_modal(self, post_url: str) -> bool:
        """Executes the full UI unsave sequence on an individual post modal.

        Sequence:
            1. Verify modal opened.
            2. Idempotency check: Skip if already showing 'Save' (already unsaved).
            3. Locate active 'Remove' / 'Saved' bookmark button via fallback cascade.
            4. Click unsave button.
            5. State verification: Confirm button state flips to 'Save'.
            6. Dismiss modal cleanly.

        Args:
            post_url: Direct URL of the post being processed.

        Returns:
            True if the post was successfully unsaved or already unsaved; False on error.
        """
        try:
            self.wait_for_modal_open()
        except TimeoutException:
            logger.warning(f"Modal failed to open for {post_url}. Skipping.")
            return False

        self.jitter_sleep(
            self.config.MICRO_DELAY_MIN,
            self.config.MICRO_DELAY_MAX,
            context="Pre-click introspection",
        )

        # Idempotency check
        already_unsaved = self.selector_engine.find_element(
            self.driver,
            BOOKMARK_ALREADY_UNSAVED_SELECTORS,
            category_name="already_unsaved",
            timeout=2,
        )
        if already_unsaved:
            logger.info(f"Post {post_url} is unsaved; no removal click needed.")
            self.skipped_count += 1
            self.close_modal()
            return True

        # Locate active bookmark removal button
        remove_button = self.selector_engine.find_element(
            self.driver,
            BOOKMARK_REMOVE_SELECTORS,
            category_name="bookmark_remove",
            timeout=self.config.ELEMENT_TIMEOUT,
        )
        if not remove_button:
            logger.warning(f"Could not locate active bookmark button for {post_url}.")
            self.close_modal()
            return False

        # Reset network capture right before the unsave click so modal-load queries are excluded
        try:
            self.driver.execute_script(
                "if (window.__savezero_hooked) window.__savezero_capture = [];"
            )
        except Exception as capture_reset_error:
            logger.debug("Could not reset API capture before unsave: %s", capture_reset_error)

        self.safe_click(remove_button, description="Remove Bookmark Button")
        self.jitter_sleep(
            self.config.MICRO_DELAY_MIN,
            self.config.MICRO_DELAY_MAX,
            context="Post-click state sync",
        )

        # State toggle verification
        try:
            WebDriverWait(self.driver, 4).until(
                lambda d: self.selector_engine.find_element(
                    d,
                    BOOKMARK_ALREADY_UNSAVED_SELECTORS,
                    category_name="already_unsaved",
                    timeout=1,
                )
                is not None
            )
            self.cleared_count += 1
        except TimeoutException:
            logger.warning(f"Bookmark state did not confirm unsaved for {post_url}.")
            self.close_modal()
            return False

        self.close_modal()
        return True

    # -------------------------------------------------------------------------
    # Infinite Scrolling & Navigation
    # -------------------------------------------------------------------------
    def smooth_scroll_down(self) -> None:
        """Scrolls directly to document bottom to trigger Instagram's GraphQL infinite scroll."""
        logger.info("Scrolling to bottom of viewport to trigger Instagram infinite scroll...")
        scroll_script = """
            window.scrollTo({
                top: document.body.scrollHeight,
                left: 0,
                behavior: 'smooth'
            });
        """
        self.driver.execute_script(scroll_script)
        self.jitter_sleep(2.5, 4.0, context="Infinite Scroll Hydration")

    def extract_shortcode(self, href: str) -> Optional[str]:
        """Extracts the unique alphanumeric shortcode from an Instagram post/reel URL.

        Args:
            href: Full URL string (e.g. 'https://www.instagram.com/p/C7kX8s0.../').

        Returns:
            The isolated shortcode string (e.g. 'C7kX8s0...'), or the raw href on fallback.
        """
        try:
            path_segments = [seg for seg in urlparse(href).path.split("/") if seg]
            for index, segment in enumerate(path_segments[:-1]):
                if segment in ("p", "reel"):
                    return path_segments[index + 1]
        except ValueError:
            pass
        return href

    def get_unprocessed_grid_links(self) -> List[Tuple[WebElement, str, str]]:
        """Scans current DOM for post links and filters out shortcodes already processed.

        Returns:
            List of tuples: (WebElement, full_href, shortcode).
        """
        grid_elements = self.selector_engine.find_all_elements(self.driver, GRID_POST_SELECTORS)
        unprocessed = []
        for elem in grid_elements:
            try:
                href = elem.get_attribute("href")
                if not href:
                    continue
                shortcode = self.extract_shortcode(href)
                if shortcode and shortcode not in self.processed_shortcodes:
                    unprocessed.append((elem, href, shortcode))
            except StaleElementReferenceException:
                continue
        return unprocessed

    def _has_explicit_empty_saved_state(self) -> bool:
        """Return True only when Instagram visibly reports an empty saved collection."""
        main_text = self.driver.execute_script(
            "return document.querySelector('main')?.innerText || '';"
        )
        normalized_text = " ".join(str(main_text).lower().split())
        empty_markers = (
            "no saved posts",
            "no posts yet",
            "you haven't saved any posts",
            "save posts you like",
            "posts you save will appear here",
            "save photos and videos to your collection",
        )
        return any(marker in normalized_text for marker in empty_markers)

    # -------------------------------------------------------------------------
    # Authentication Gate
    # -------------------------------------------------------------------------
    def is_login_page(self) -> bool:
        """Check whether login is required or the saved page has not rendered.

        Inspect the URL path rather than query parameters to avoid false-positives from
        redirects that retain a query such as '?__coig_login=1'.

        Returns:
            True for a login route or an unrendered saved page; False otherwise.
        """
        parsed = urlparse(self.driver.current_url.lower())
        if "/accounts/login" in parsed.path or parsed.path == "/login":
            return True
        if self.driver.find_elements(By.NAME, "username"):
            return True
        if "/saved/" in parsed.path:
            has_posts = bool(
                self.selector_engine.find_all_elements(self.driver, GRID_POST_SELECTORS)
            )
            return not has_posts and not self._has_explicit_empty_saved_state()
        return False

    def ensure_authenticated(self, target_url: str) -> None:
        """Wait for an authenticated Saved page to render before starting.

        Args:
            target_url: Destination URL to navigate to once login is detected.

        Raises:
            TimeoutException: If login is not completed within 5 minutes.
        """
        if self.is_login_page():
            logger.info("=" * 60)
            logger.warning("[AUTHENTICATION OR PAGE LOAD REQUIRED]")
            logger.warning("Instagram did not render an authenticated saved collection.")
            logger.warning(
                "Please log into the correct account, complete 2FA, and confirm the All posts grid loads."
            )
            logger.warning("SaveZero will automatically detect your login and continue...")
            logger.info("=" * 60)

            timeout = 300  # 5 minutes
            start_wait = time.time()
            while time.time() - start_wait < timeout:
                time.sleep(2)
                if not self.is_login_page():
                    logger.info("Saved collection rendered. Proceeding...")
                    if "/saved/" not in self.driver.current_url.lower():
                        self.driver.get(target_url)
                    self.jitter_sleep(3.5, 5.5, context="Post-login collection load")
                    return
            raise TimeoutException("Authentication timed out after 5 minutes.")

    # -------------------------------------------------------------------------
    # Fast In-Browser API Mode (GraphQL Capture, Cache & Replay)
    # -------------------------------------------------------------------------
    def _load_graphql_cache(self) -> None:
        """Loads a previously captured GraphQL unsave template from disk."""
        if not self._graphql_cache_path.exists():
            return
        try:
            data = json.loads(self._graphql_cache_path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and isinstance(data.get("url"), str)
                and "graphql" in data["url"].lower()
                and isinstance(data.get("headers"), dict)
                and isinstance(data.get("body"), str)
            ):
                self._captured_unsave_template = data
                logger.info(
                    f"[API Cache] Loaded cached GraphQL template from '{self._graphql_cache_path}'."
                )
            else:
                logger.warning("[API Cache] Discarding invalid cached request template.")
                self._clear_graphql_cache()
        except (OSError, json.JSONDecodeError) as e:
            logger.debug(f"[API Cache] Could not load GraphQL cache: {e}")

    def _save_graphql_cache(self) -> None:
        """Persists the captured GraphQL unsave template to disk for future runs."""
        if not self._captured_unsave_template:
            return
        try:
            self._graphql_cache_path.write_text(
                json.dumps(self._captured_unsave_template, indent=2),
                encoding="utf-8",
            )
            logger.info(
                f"[API Cache] Saved GraphQL template to '{self._graphql_cache_path}'."
            )
        except OSError as e:
            logger.debug(f"[API Cache] Could not save GraphQL cache: {e}")

    def _clear_graphql_cache(self) -> None:
        """Clears the in-memory and on-disk GraphQL template when expired or stale."""
        self._captured_unsave_template = None
        self._consecutive_template_failures = 0
        self._api_template_verified = False
        try:
            if self._graphql_cache_path.exists():
                self._graphql_cache_path.unlink()
        except OSError as e:
            logger.debug(f"[API Cache] Could not remove GraphQL cache: {e}")

    @staticmethod
    def _is_devtools_disconnect(exc: BaseException) -> bool:
        """Return True if an exception indicates a dropped Chrome DevTools session."""
        err_str = str(exc).lower()
        return any(
            token in err_str
            for token in (
                "invalid session id",
                "disconnected",
                "not connected to devtools",
                "no such window",
            )
        )

    def _recover_driver(self, target_url: str, attempt: int, max_attempts: int) -> None:
        """Tear down a broken Chrome session and relaunch at target_url."""
        logger.warning(
            f"\n[SELF-HEALING RECOVERY] Chrome connection dropped."
            f"\nAuto-restarting Chrome and resuming cleanly (attempt {attempt}/{max_attempts})...\n"
        )
        self.cleanup()
        time.sleep(4)
        self.init_driver()
        self.driver.get(target_url)
        self.jitter_sleep(4.0, 6.0)
        self.ensure_authenticated(target_url)

    def shortcode_to_media_id(self, shortcode: str) -> int:
        """Converts an Instagram Base64 URL shortcode into its 64-bit integer media_id.

        Instagram shortcodes are custom Base64 representations of the underlying 64-bit
        database primary key. This function decodes the shortcode locally with zero network calls.

        Args:
            shortcode: The post shortcode string (e.g. 'C7kX8s0...').

        Returns:
            The 64-bit integer media_id required by Instagram's unsave API endpoint.
        """
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        media_id = 0
        for char in shortcode:
            media_id = media_id * 64 + alphabet.index(char)
        if media_id > (1 << 64) - 1:
            raise ValueError(f"Shortcode {shortcode!r} exceeds the 64-bit media ID range.")
        return media_id

    @staticmethod
    def _media_id_from_image_url(image_url: str) -> Optional[int]:
        """Extract a standalone media ID from an Instagram CDN image cache key."""
        cache_keys = parse_qs(urlparse(image_url).query).get("ig_cache_key", [])
        for cache_key in cache_keys:
            encoded_id = cache_key.split(".", 1)[0].replace(" ", "+")
            try:
                decoded_id = base64.b64decode(
                    encoded_id, altchars=b"-_", validate=True
                ).decode("ascii")
            except (binascii.Error, UnicodeDecodeError, ValueError):
                continue
            if not decoded_id.isdecimal():
                continue
            media_id = int(decoded_id)
            if 0 < media_id <= (1 << 64) - 1:
                return media_id
        return None

    def resolve_media_id(self, elem: WebElement, shortcode: str) -> Optional[int]:
        """Resolve a post ID from its shortcode, falling back to a safe CDN cache key."""
        try:
            return self.shortcode_to_media_id(shortcode)
        except ValueError:
            pass

        try:
            images = elem.find_elements(By.TAG_NAME, "img")
            for image in images:
                media_id = self._media_id_from_image_url(image.get_attribute("src") or "")
                if media_id is not None:
                    logger.info(
                        f"Resolved media ID from image cache key for {shortcode}."
                    )
                    return media_id
        except StaleElementReferenceException:
            return None
        return None

    def capture_live_unsave_template(
        self, elem: WebElement, href: str, shortcode: str, media_id: int
    ) -> bool:
        """Hooks fetch/XHR, performs one UI unsave, and learns the live GraphQL/API request.

        Args:
            elem: Grid link WebElement for the post to unsave via UI.
            href: Post URL.
            shortcode: Post shortcode.
            media_id: Numeric 64-bit media ID.

        Returns:
            True if a reusable request template was captured, False otherwise.
        """
        logger.info(
            "[API Capture] Intercepting one UI unsave click to learn Instagram's live endpoint..."
        )
        hook_script = """
        if (!window.__savezero_hooked) {
            window.__savezero_hooked = true;
            window.__savezero_capture = [];

            const origFetch = window.fetch;
            window.fetch = function(input, init) {
                try {
                    const url = typeof input === 'string' ? input : (input && input.url) || '';
                    const method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
                    if (method === 'POST') {
                        const headers = {};
                        if (init && init.headers) {
                            if (init.headers instanceof Headers) {
                                init.headers.forEach((v, k) => { headers[k] = v; });
                            } else if (Array.isArray(init.headers)) {
                                init.headers.forEach(([k, v]) => { headers[k] = v; });
                            } else {
                                Object.assign(headers, init.headers);
                            }
                        }
                        let body = '';
                        if (init && init.body != null) {
                            if (typeof init.body === 'string') body = init.body;
                            else if (init.body instanceof URLSearchParams) body = init.body.toString();
                        }
                        window.__savezero_capture.push({ type: 'fetch', url, method, headers, body });
                    }
                } catch (e) {}
                return origFetch.apply(this, arguments);
            };

            const origOpen = XMLHttpRequest.prototype.open;
            const origSetHeader = XMLHttpRequest.prototype.setRequestHeader;
            const origSend = XMLHttpRequest.prototype.send;

            XMLHttpRequest.prototype.open = function(method, url) {
                this.__szMethod = (method || 'GET').toUpperCase();
                this.__szUrl = url || '';
                this.__szHeaders = {};
                return origOpen.apply(this, arguments);
            };
            XMLHttpRequest.prototype.setRequestHeader = function(k, v) {
                if (this.__szHeaders) this.__szHeaders[k] = v;
                return origSetHeader.apply(this, arguments);
            };
            XMLHttpRequest.prototype.send = function(body) {
                try {
                    if (this.__szMethod === 'POST') {
                        let bodyStr = '';
                        if (typeof body === 'string') bodyStr = body;
                        else if (body instanceof URLSearchParams) bodyStr = body.toString();
                        window.__savezero_capture.push({
                            type: 'xhr',
                            url: this.__szUrl,
                            method: this.__szMethod,
                            headers: this.__szHeaders || {},
                            body: bodyStr,
                        });
                    }
                } catch (e) {}
                return origSend.apply(this, arguments);
            };
        }
        window.__savezero_capture = [];
        """
        self.driver.execute_script(hook_script)

        try:
            self.safe_click(elem, description=f"Post thumbnail ({shortcode}) for API capture")
            success = self.process_post_modal(href)
        except Exception as e:
            logger.warning(f"[API Capture] UI modal click failed during capture: {e}")
            return False

        if not success:
            logger.warning("[API Capture] UI unsave was not confirmed; refusing to cache a request.")
            return False
        self.processed_shortcodes.add(shortcode)

        captured: List[Dict[str, Any]] = self.driver.execute_script(
            "return window.__savezero_capture || [];"
        )
        media_str = str(media_id)

        # Only replay the GraphQL unsave mutation, never unrelated POSTs with matching IDs.
        best_match: Optional[Dict[str, Any]] = None
        for req in captured:
            if self._is_unsave_graphql_request(req, str(media_id), shortcode):
                best_match = req
                break

        if not best_match:
            logger.warning(
                f"[API Capture] Captured {len(captured)} POST(s), but none matched media_id={media_str}."
            )
            return False

        forbidden_headers = {
            "content-length",
            "host",
            "origin",
            "referer",
            "cookie",
            "user-agent",
            "connection",
            "accept-encoding",
        }
        clean_headers = {
            k: v
            for k, v in (best_match.get("headers") or {}).items()
            if k.lower() not in forbidden_headers and not k.lower().startswith("sec-")
        }

        tpl_url = (best_match.get("url") or "").replace(media_str, "{MEDIA_ID}").replace(
            shortcode, "{SHORTCODE}"
        )
        tpl_body = (best_match.get("body") or "").replace(media_str, "{MEDIA_ID}").replace(
            shortcode, "{SHORTCODE}"
        )

        self._captured_unsave_template = {
            "url": tpl_url,
            "headers": clean_headers,
            "body": tpl_body,
        }
        self._api_template_verified = False
        self._save_graphql_cache()
        friendly = ""
        for part in tpl_body.split("&"):
            if part.startswith("fb_api_req_friendly_name="):
                friendly = part.split("=", 1)[1]
                break
        friendly_info = f", friendly_name={friendly}" if friendly else ""
        logger.info(
            f"[API Capture] Successfully learned live unsave request ({best_match.get('type')} -> {tpl_url}{friendly_info}). Resuming fast API mode!"
        )
        return True

    @staticmethod
    def _is_unsave_graphql_request(
        request: Dict[str, Any], media_id: str, shortcode: str
    ) -> bool:
        url = str(request.get("url") or "")
        body = str(request.get("body") or "")
        haystack = f"{url}\n{body}".lower()
        return (
            "graphql" in url.lower()
            and (media_id in haystack or shortcode.lower() in haystack)
            and "unsave" in haystack
            and "loadpostquery" not in haystack
            and "postactionload" not in haystack
        )

    def replay_captured_unsave(self, media_id: int, shortcode: str) -> Dict[str, Any]:
        """Replays the captured live GraphQL/API unsave request for a given post."""
        tpl = self._captured_unsave_template
        if not tpl:
            return {"status_code": 0, "error": "No captured template"}

        media_str = str(media_id)
        target_url = tpl["url"].replace("{MEDIA_ID}", media_str).replace("{SHORTCODE}", shortcode)
        body = tpl["body"].replace("{MEDIA_ID}", media_str).replace("{SHORTCODE}", shortcode)
        headers = dict(tpl["headers"])

        script = """
        const callback = arguments[arguments.length - 1];
        const targetUrl = arguments[0];
        const bodyStr = arguments[1];
        const headers = arguments[2] || {};
        const getCookie = (name) => {
            const value = `; ${document.cookie}`;
            const parts = value.split(`; ${name}=`);
            if (parts.length === 2) return parts.pop().split(';').shift();
            return '';
        };
        const csrfToken = getCookie('csrftoken');
        if (csrfToken) {
            headers['x-csrftoken'] = csrfToken;
        }
        fetch(targetUrl, {
            method: 'POST',
            headers: headers,
            body: bodyStr,
            credentials: 'include'
        })
        .then(async (res) => {
            const text = await res.text();
            try {
                return callback({ status_code: res.status, json: JSON.parse(text) });
            } catch(e) {
                return callback({ status_code: res.status, raw: text });
            }
        })
        .catch((err) => callback({ status_code: 0, error: err.toString() }));
        """
        return self.driver.execute_async_script(script, target_url, body, headers)

    def verify_api_unsave_state(self, href: str) -> Tuple[bool, bool]:
        """Verify removal from the grid, including when the removed post was the last one."""
        self.driver.refresh()
        try:
            WebDriverWait(self.driver, self.config.MODAL_TIMEOUT).until(
                lambda driver: driver.execute_script(
                    "return document.readyState === 'complete' "
                    "&& location.pathname.includes('/saved/') "
                    "&& document.querySelector('main') !== null;"
                )
                and (
                    bool(self.selector_engine.find_all_elements(driver, GRID_POST_SELECTORS))
                    or self._has_explicit_empty_saved_state()
                )
            )
        except TimeoutException:
            logger.warning("[API Capture] Saved collection did not finish loading for verification.")
            return False, False

        if self.is_login_page():
            logger.warning("[API Capture] Authentication was lost during API verification.")
            return False, False

        target_path = urlparse(href).path.rstrip("/") + "/"
        target_links = self.driver.find_elements(By.XPATH, f"//a[@href='{target_path}']")
        return True, not target_links

    @staticmethod
    def _is_successful_graphql_response(response: Dict[str, Any]) -> bool:
        """Return True only for a successful HTTP response with GraphQL data."""
        payload = response.get("json")
        data = payload.get("data") if isinstance(payload, dict) else None
        return (
            response.get("status_code") == 200
            and isinstance(payload, dict)
            and isinstance(data, dict)
            and bool(data)
            and not payload.get("errors")
        )

    @staticmethod
    def _is_unavailable_media_response(response: Dict[str, Any]) -> bool:
        """Return True for GraphQL errors that explicitly report unavailable media."""
        payload = response.get("json")
        errors = payload.get("errors") if isinstance(payload, dict) else None
        if not isinstance(errors, list):
            return False
        for error in errors:
            if not isinstance(error, dict):
                continue
            text = " ".join(
                str(error.get(field, ""))
                for field in ("description", "description_raw", "summary", "message")
            ).lower()
            if error.get("code") == 2031001 or "media is no longer available" in text:
                return True
        return False

    def run_api_mode(self, target_url: str) -> bool:
        """Executes fast in-browser API clearing with self-healing DevTools auto-recovery.

        Args:
            target_url: Destination URL of the saved collection.

        Returns:
            True if API mode finished normally, or False if GraphQL capture failed
            and execution should fall back to Visual UI Mode.
        """
        idle_scroll_count = 0
        start_time = time.time()
        logger.info(
            "Fast In-Browser API Mode active: Unsaving at ~1.5s per post (no modal rendering lag)."
        )

        max_session_reconnects = 5
        reconnect_attempts = 0
        fallback_to_ui = False

        while reconnect_attempts < max_session_reconnects:
            reconnecting = False
            try:
                while True:
                    self.detect_action_block()
                    candidates = self.get_unprocessed_grid_links()

                    if not candidates:
                        idle_scroll_count += 1
                        logger.info(
                            f"Scanning viewport for more posts (attempt {idle_scroll_count}/{self.config.MAX_IDLE_SCROLLS})..."
                        )
                        if idle_scroll_count in (2, 4):
                            # Auto-refresh: Since prior posts were unsaved in the database,
                            # reloading the page immediately brings the next batch of 24-36 items to top
                            logger.info(
                                "Refreshing page to load freshly surfaced saved posts into view..."
                            )
                            self.driver.refresh()
                            self.jitter_sleep(4.0, 6.0, context="Post-refresh Hydration")
                            continue
                        elif idle_scroll_count >= self.config.MAX_IDLE_SCROLLS:
                            if self._has_explicit_empty_saved_state():
                                logger.info(
                                    "Instagram confirms there are no saved posts. "
                                    "Collection clearing complete!"
                                )
                            else:
                                logger.error(
                                    "No saved-post links appeared, and Instagram did not "
                                    "show an empty-collection message. Stopping without "
                                    "claiming completion. Check that the SaveZero Chrome "
                                    "profile is logged into the correct account and that "
                                    "All posts is selected."
                                )
                            return True

                        self.smooth_scroll_down()
                        continue

                    idle_scroll_count = 0

                    for elem, href, shortcode in candidates:
                        attempt = self.attempt_counts.get(shortcode, 0) + 1
                        self.attempt_counts[shortcode] = attempt
                        media_id = self.resolve_media_id(elem, shortcode)

                        if media_id is None:
                            logger.warning(
                                f"Could not resolve media ID for {shortcode}. Marking as failed."
                            )
                            self.failed_count += 1
                            self.processed_shortcodes.add(shortcode)
                            continue

                        if not self._captured_unsave_template:
                            self.attempt_counts.pop(shortcode, None)
                            if self.capture_live_unsave_template(elem, href, shortcode, media_id):
                                reconnect_attempts = 0
                                time.sleep(
                                    round(
                                        random.uniform(
                                            self.config.API_MIN_DELAY, self.config.API_MAX_DELAY
                                        ),
                                        2,
                                    )
                                )
                                self.check_batch_pause()
                                continue
                            fallback_to_ui = True
                            return False

                        logger.info(
                            f"[{self.cleared_count + 1}] Fast Unsave -> {shortcode} (Media ID: {media_id})"
                        )
                        resp = self.replay_captured_unsave(media_id, shortcode)
                        status_code = resp.get("status_code", 0)
                        json_payload = resp.get("json") or {}

                        if self._is_successful_graphql_response(resp):
                            first_replay_verified = False
                            if not self._api_template_verified:
                                checked, absent_from_grid = self.verify_api_unsave_state(href)
                                if not checked:
                                    logger.warning(
                                        "[API Capture] GraphQL returned HTTP 200, but the unsave "
                                        "could not be verified in the saved grid. Clearing the template "
                                        "and continuing in UI mode."
                                    )
                                    self._clear_graphql_cache()
                                    fallback_to_ui = True
                                    return False
                                if not absent_from_grid:
                                    logger.warning(
                                        "[API Capture] GraphQL replay did not unsave the "
                                        "post. Clearing cache and recapturing a live request."
                                    )
                                    self._clear_graphql_cache()
                                    self.processed_shortcodes.add(shortcode)
                                    self.attempt_counts.pop(shortcode, None)
                                    duration = round(
                                        random.uniform(
                                            self.config.API_MIN_DELAY, self.config.API_MAX_DELAY
                                        ),
                                        2,
                                    )
                                    time.sleep(duration)
                                    self.check_batch_pause()
                                    break
                                self._api_template_verified = True
                                logger.info(
                                    "[API Capture] First GraphQL replay verified in the saved grid."
                                )
                                first_replay_verified = True
                            self.cleared_count += 1
                            self.processed_shortcodes.add(shortcode)
                            self.attempt_counts.pop(shortcode, None)
                            self._consecutive_template_failures = 0
                            self._recaptured_on_failure = False
                            if first_replay_verified:
                                self.check_batch_pause()
                                break
                        elif status_code == 400 and "checkpoint_required" in str(resp):
                            raise ActionBlockedException("Instagram checkpoint challenge required.")
                        elif status_code == 429:
                            raise ActionBlockedException("Rate limit 429 received from Instagram.")
                        elif self._is_unavailable_media_response(resp):
                            logger.info(
                                f"Post {shortcode} is no longer available; skipping this item."
                            )
                            self.skipped_count += 1
                            self.processed_shortcodes.add(shortcode)
                            self.attempt_counts.pop(shortcode, None)
                        elif self._consecutive_template_failures >= 1 and not self._recaptured_on_failure:
                            logger.warning(
                                f"[API Capture] GraphQL template failed repeatedly (status {status_code}). "
                                "Clearing cache and re-capturing live request..."
                            )
                            self._clear_graphql_cache()
                            self._recaptured_on_failure = True
                            self.attempt_counts.pop(shortcode, None)
                            if self.capture_live_unsave_template(elem, href, shortcode, media_id):
                                reconnect_attempts = 0
                                time.sleep(
                                    round(
                                        random.uniform(
                                            self.config.API_MIN_DELAY, self.config.API_MAX_DELAY
                                        ),
                                        2,
                                    )
                                )
                                self.check_batch_pause()
                                break
                            fallback_to_ui = True
                            return False
                        else:
                            self._consecutive_template_failures += 1
                            err_detail = ""
                            if isinstance(json_payload, dict) and json_payload.get("errors"):
                                err_detail = f" -> {json_payload['errors']}"
                            elif resp.get("error"):
                                err_detail = f" -> {resp['error']}"
                            logger.warning(
                                f"Unsave failed for {shortcode} with status {status_code}{err_detail} "
                                f"(attempt {attempt}/{self.config.MAX_POST_RETRIES})."
                            )
                            logger.debug(f"API response for {shortcode}: {resp}")
                            if attempt >= self.config.MAX_POST_RETRIES:
                                self.failed_count += 1
                                self.processed_shortcodes.add(shortcode)
                                self.attempt_counts.pop(shortcode, None)

                        reconnect_attempts = 0

                        # Fast API delay (1.2s - 2.0s)
                        duration = round(
                            random.uniform(self.config.API_MIN_DELAY, self.config.API_MAX_DELAY), 2
                        )
                        time.sleep(duration)

                        # Check tiered milestone and micro-breather cooldowns
                        self.check_batch_pause()

            except KeyboardInterrupt:
                logger.info("Script manually interrupted by user (Ctrl+C). Cleaning up...")
                break
            except ActionBlockedException as abe:
                logger.critical(
                    f"\n[CRITICAL WARNING] {abe}\nExecution halted to safeguard your account."
                )
                break
            except Exception as e:
                if self._is_devtools_disconnect(e):
                    reconnect_attempts += 1
                    self._recover_driver(target_url, reconnect_attempts, max_session_reconnects)
                    idle_scroll_count = 0
                    reconnecting = True
                    continue
                else:
                    logger.exception(f"Unexpected error in API mode: {e}")
                    break
            finally:
                if not fallback_to_ui and not reconnecting:
                    elapsed = round(time.time() - start_time, 1)
                    self.print_summary(elapsed)
                    self.cleanup()
        return True

    # -------------------------------------------------------------------------
    # Main Engine Entrypoint & UI Mode Loop
    # -------------------------------------------------------------------------
    def run(self, saved_url: Optional[str] = None) -> None:
        """Main execution entrypoint for SaveZero.

        Initializes driver, verifies authentication, routes to selected engine mode (api/ui),
        and orchestrates error recovery and progress tracking.

        Args:
            saved_url: Optional override destination URL. Defaults to config.TARGET_SAVED_URL.
        """
        target_url = saved_url or self.config.TARGET_SAVED_URL

        if not self.driver:
            self.init_driver()

        logger.info(f"Navigating to Instagram Saved Posts: {target_url}")
        self.driver.get(target_url)
        self.jitter_sleep(4.0, 6.0, context="Initial page load")
        self.ensure_authenticated(target_url)

        # Route to high-speed API engine if selected
        if self.config.MODE == "api":
            if self.run_api_mode(target_url):
                return
            logger.warning(
                "API mode could not verify or capture the GraphQL unsave request. "
                "Automatically falling back to Visual UI Mode..."
            )
            self.driver.get(target_url)
            self.jitter_sleep(3.5, 5.5, context="Reloading collection for UI fallback")

        # Fallback: Visual UI Interaction Engine
        idle_scroll_count = 0
        start_time = time.time()
        max_session_reconnects = 5
        reconnect_attempts = 0

        while reconnect_attempts < max_session_reconnects:
            reconnecting = False
            try:
                while True:
                    self.detect_action_block()
                    candidates = self.get_unprocessed_grid_links()

                    if not candidates:
                        idle_scroll_count += 1
                        logger.info(
                            f"No new unvisited posts in viewport (attempt {idle_scroll_count}/{self.config.MAX_IDLE_SCROLLS})."
                        )
                        if idle_scroll_count in (2, 4):
                            logger.info(
                                "Refreshing page to pull freshly surfaced saved posts into view..."
                            )
                            self.driver.refresh()
                            self.jitter_sleep(4.0, 6.0, context="Post-refresh Hydration")
                            continue
                        elif idle_scroll_count >= self.config.MAX_IDLE_SCROLLS:
                            if self._has_explicit_empty_saved_state():
                                logger.info(
                                    "Instagram confirms there are no saved posts. "
                                    "Collection clearing complete!"
                                )
                            else:
                                logger.error(
                                    "No saved-post links appeared, and Instagram did not "
                                    "show an empty-collection message. Stopping without "
                                    "claiming completion. Check that the SaveZero Chrome "
                                    "profile is logged into the correct account and that "
                                    "All posts is selected."
                                )
                            return

                        self.smooth_scroll_down()
                        continue

                    idle_scroll_count = 0

                    for elem, href, shortcode in candidates:
                        logger.info(f"[{self.cleared_count + 1}] Processing post: {href}")

                        retries = 0
                        success = False

                        while retries < self.config.MAX_POST_RETRIES and not success:
                            try:
                                self.safe_click(elem, description=f"Post thumbnail ({shortcode})")
                                success = self.process_post_modal(href)
                            except StaleElementReferenceException:
                                logger.warning(
                                    f"Stale element on thumbnail {shortcode}. Re-querying..."
                                )
                                try:
                                    refreshed = self.driver.find_element(
                                        By.XPATH, f"//a[contains(@href, '{shortcode}')]"
                                    )
                                    self.safe_click(refreshed, description="Refreshed thumbnail")
                                    success = self.process_post_modal(href)
                                except Exception:
                                    break
                            except TimeoutException as te:
                                logger.warning(f"Timeout on {shortcode}: {te}")
                                self.close_modal()
                            except Exception as e:
                                logger.warning(f"Hiccup on post {shortcode}: {e}")
                                self.close_modal()

                            retries += 1

                        if not success:
                            self.failed_count += 1
                            self.processed_shortcodes.add(shortcode)
                            logger.error(
                                f"Failed to clear post {shortcode} after {retries} retries. Continuing."
                            )
                        else:
                            self.processed_shortcodes.add(shortcode)

                        reconnect_attempts = 0
                        self.action_cooldown()
                        self.check_batch_pause()

            except KeyboardInterrupt:
                logger.info("Script manually interrupted by user (Ctrl+C). Cleaning up...")
                break
            except ActionBlockedException as abe:
                logger.critical(
                    f"\n[CRITICAL WARNING] {abe}\nExecution halted to safeguard your account."
                )
                break
            except Exception as e:
                if self._is_devtools_disconnect(e):
                    reconnect_attempts += 1
                    self._recover_driver(target_url, reconnect_attempts, max_session_reconnects)
                    idle_scroll_count = 0
                    reconnecting = True
                    continue
                else:
                    logger.exception(f"Unexpected fatal error encountered: {e}")
                    break
            finally:
                if not reconnecting:
                    elapsed = round(time.time() - start_time, 1)
                    self.print_summary(elapsed)
                    self.cleanup()

    def print_summary(self, elapsed_seconds: float) -> None:
        """Displays formatted execution metrics upon script completion or interruption.

        Args:
            elapsed_seconds: Total execution duration in seconds.
        """
        logger.info("=" * 60)
        logger.info(" SAVEZERO - EXECUTION SUMMARY")
        logger.info("=" * 60)
        logger.info(f" Total Elapsed Time:      {elapsed_seconds} seconds")
        logger.info(f" Successfully Cleared:    {self.cleared_count}")
        logger.info(f" Already Unsaved/Skipped: {self.skipped_count}")
        logger.info(f" Failed / Retried Out:    {self.failed_count}")
        logger.info(f" Unique Posts Handled:    {len(self.processed_shortcodes)}")
        logger.info("=" * 60)

    def cleanup(self) -> None:
        """Safely terminates the active Chrome browser session."""
        if self.driver:
            logger.info("Closing browser session...")
            try:
                self.driver.quit()
            except Exception as cleanup_error:
                logger.warning("Browser session cleanup failed: %s", cleanup_error)
            self.driver = None


def main() -> None:
    """Parse command-line options and launch the cleanser."""
    parser = argparse.ArgumentParser(
        description="SaveZero - Programmatically traverse and unsave thousands of Instagram saved posts.",
        epilog=(
            "Examples:\n"
            "  python cleaner.py --username your_instagram_username\n"
            "  run.bat --username your_instagram_username\n"
            "  ./run.sh --username your_instagram_username\n"
            "  savezero --username your_instagram_username\n"
            "  savezero --url https://www.instagram.com/your_username/saved/all-posts/\n"
            "\n"
            "If --username is omitted, INSTAGRAM_USERNAME is read from .env; "
            "otherwise SaveZero prompts for it.\n"
            "The run.bat and run.sh launchers create a project environment and install "
            "missing dependencies automatically."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-u", "--username", type=str, help="Instagram username to clear saved posts for."
    )
    parser.add_argument(
        "-m",
        "--mode",
        type=str,
        choices=["api", "ui"],
        help="Clearing engine mode: 'api' (fast in-browser API ~1.5s/post) or 'ui' (visual modal clicks).",
    )
    parser.add_argument(
        "--url", type=str, help="Direct custom URL for a specific saved collection."
    )
    args = parser.parse_args()

    # Instantiate runtime configuration (apply CLI mode before __post_init__ validation)
    config = ScraperConfig(MODE=args.mode.lower()) if args.mode else ScraperConfig()
    if args.username:
        config.INSTAGRAM_USERNAME = args.username
        config.TARGET_SAVED_URL = f"https://www.instagram.com/{args.username}/saved/all-posts/"
    if args.url:
        config.TARGET_SAVED_URL = args.url

    # Interactive prompt if username is unspecified
    if (
        config.INSTAGRAM_USERNAME in ("your_username", "your_username_here", "", None)
        and not args.url
    ):
        print("\n" + "=" * 60)
        print(" SAVEZERO - INSTAGRAM SAVED POSTS CLEANSER")
        print("=" * 60)
        entered_user = input("Please enter your Instagram username (without @): ").strip()
        if entered_user:
            config.INSTAGRAM_USERNAME = entered_user
            config.TARGET_SAVED_URL = f"https://www.instagram.com/{entered_user}/saved/all-posts/"
        else:
            print("No username provided. Exiting.")
            sys.exit(1)

    # Launch cleanser
    cleanser = SaveZeroCleanser(config=config)
    try:
        cleanser.run()
    finally:
        cleanser.cleanup()


# -----------------------------------------------------------------------------
# CLI Entrypoint
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    main()
