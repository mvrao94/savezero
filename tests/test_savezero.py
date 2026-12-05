"""Unit tests for SaveZero configuration, shortcode decoding, and GraphQL cache/replay."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from cleaner import SaveZeroCleanser
from config import ScraperConfig


class TestScraperConfig(unittest.TestCase):
    """Tests for ScraperConfig validation rules."""

    def test_valid_defaults(self) -> None:
        cfg = ScraperConfig(MODE="api")
        self.assertEqual(cfg.MODE, "api")

    def test_invalid_mode_raises(self) -> None:
        with self.assertRaises(ValueError):
            ScraperConfig(MODE="invalid")

    def test_negative_delay_raises(self) -> None:
        with self.assertRaises(ValueError):
            ScraperConfig(API_MIN_DELAY=-1.0)

    def test_min_greater_than_max_raises(self) -> None:
        with self.assertRaises(ValueError):
            ScraperConfig(API_MIN_DELAY=5.0, API_MAX_DELAY=2.0)


class TestSaveZeroCleanser(unittest.TestCase):
    """Tests for SaveZeroCleanser helpers and GraphQL cache/replay."""

    def _make_cleanser(self, cache_path: Path) -> SaveZeroCleanser:
        cfg = ScraperConfig(MODE="api")
        cleanser = SaveZeroCleanser(config=cfg)
        cleanser._graphql_cache_path = cache_path
        cleanser._clear_graphql_cache()
        return cleanser

    def test_shortcode_to_media_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            self.assertEqual(
                cleanser.shortcode_to_media_id("DfzTt6WO1j5"),
                4031652809336903929,
            )

    def test_graphql_cache_save_load_clear(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = Path(tmpdir) / "cache.json"
            cleanser = self._make_cleanser(cache_file)
            cleanser._captured_unsave_template = {
                "url": "/api/graphql",
                "headers": {"x-ig-app-id": "936619743392459"},
                "body": "doc_id=123&variables=%7B%22media_id%22%3A%22%7BMEDIA_ID%7D%22%7D",
            }
            cleanser._save_graphql_cache()
            self.assertTrue(cache_file.exists())

            cleanser2 = SaveZeroCleanser(config=ScraperConfig(MODE="api"))
            cleanser2._graphql_cache_path = cache_file
            cleanser2._using_cached_template = False
            cleanser2._captured_unsave_template = None
            cleanser2._load_graphql_cache()
            self.assertTrue(cleanser2._using_cached_template)
            self.assertEqual(cleanser2._captured_unsave_template["url"], "/api/graphql")

            cleanser2._clear_graphql_cache()
            self.assertFalse(cache_file.exists())
            self.assertIsNone(cleanser2._captured_unsave_template)

    def test_replay_captured_unsave_substitutes_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser._captured_unsave_template = {
                "url": "/api/graphql?id={MEDIA_ID}",
                "headers": {"x-ig-app-id": "936619743392459"},
                "body": "media={MEDIA_ID}&code={SHORTCODE}",
            }
            mock_driver = MagicMock()
            mock_driver.execute_async_script.return_value = {"status_code": 200, "json": {"data": {}}}
            cleanser.driver = mock_driver

            resp = cleanser.replay_captured_unsave(123456789, "AbC123")
            self.assertEqual(resp["status_code"], 200)
            args = mock_driver.execute_async_script.call_args[0]
            self.assertEqual(args[1], "/api/graphql?id=123456789")
            self.assertEqual(args[2], "media=123456789&code=AbC123")

    def test_is_devtools_disconnect(self) -> None:
        self.assertTrue(
            SaveZeroCleanser._is_devtools_disconnect(RuntimeError("not connected to DevTools"))
        )
        self.assertFalse(
            SaveZeroCleanser._is_devtools_disconnect(ValueError("unrelated error"))
        )


if __name__ == "__main__":
    unittest.main()
