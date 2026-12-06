"""Unit tests for SaveZero configuration, shortcode decoding, and GraphQL cache/replay."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from cleaner import SaveZeroCleanser
from config import ScraperConfig, _get_env_float, _get_env_int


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

    def test_nonfinite_delay_raises(self) -> None:
        with self.assertRaisesRegex(ValueError, "API_MIN_DELAY"):
            ScraperConfig(API_MIN_DELAY=float("nan"))

    def test_invalid_environment_values_raise_instead_of_defaulting(self) -> None:
        with patch("config.os.getenv", return_value="invalid"):
            with self.assertRaisesRegex(ValueError, "TEST_FLOAT"):
                _get_env_float("TEST_FLOAT", 1.0)
            with self.assertRaisesRegex(ValueError, "TEST_INT"):
                _get_env_int("TEST_INT", 1)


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

    def test_shortcode_to_media_id_rejects_values_over_64_bits(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            with self.assertRaises(ValueError):
                cleanser.shortcode_to_media_id("DgLLU9KDAZCDYhWQfK4oh2KzZHdBQiG9BIPvcs0")

    def test_blank_saved_page_is_not_treated_as_an_empty_collection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.execute_script.return_value = ""

            self.assertFalse(cleanser._has_explicit_empty_saved_state())

    def test_explicit_empty_saved_message_is_recognized(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.execute_script.return_value = (
                "Start Saving\nSave photos and videos to your collection."
            )

            self.assertTrue(cleanser._has_explicit_empty_saved_state())

    def test_explicit_empty_saved_route_does_not_wait_for_authentication(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.current_url = (
                "https://www.instagram.com/user/saved/all-posts/"
            )
            cleanser.driver.find_elements.return_value = []
            cleanser.driver.execute_script.return_value = (
                "Start Saving\nSave photos and videos to your collection."
            )
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[])

            self.assertFalse(cleanser.is_login_page())

    def test_blank_saved_route_requires_authentication_or_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.current_url = (
                "https://www.instagram.com/user/saved/all-posts/"
            )
            cleanser.driver.find_elements.return_value = []
            cleanser.driver.execute_script.return_value = ""
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[])

            self.assertTrue(cleanser.is_login_page())

    def test_saved_route_driver_errors_are_not_reported_as_authenticated(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.current_url = (
                "https://www.instagram.com/user/saved/all-posts/"
            )
            cleanser.driver.find_elements.side_effect = RuntimeError("driver disconnected")

            with self.assertRaisesRegex(RuntimeError, "driver disconnected"):
                cleanser.is_login_page()

    def test_populated_saved_route_is_not_treated_as_login_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.current_url = (
                "https://www.instagram.com/user/saved/all-posts/"
            )
            cleanser.driver.find_elements.return_value = []
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[MagicMock()])

            self.assertFalse(cleanser.is_login_page())

    def test_resolve_media_id_uses_standalone_image_cache_key_for_opaque_shortcode(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            image = MagicMock()
            image.get_attribute.return_value = (
                "https://cdn.example/image.jpg?"
                "ig_cache_key=NDAyNTI0Mzk5Mjc4NjQ2NTUyMg%3D%3D.3-ccb7-5"
            )
            post = MagicMock()
            post.find_elements.return_value = [image]

            self.assertEqual(
                cleanser.resolve_media_id(
                    post, "DfcihW0T_Ly4Rrq2lynmSimsTWWXRshAYkNAiE0"
                ),
                4025243992786465522,
            )

    def test_image_cache_key_rejects_concatenated_rendition_ids(self) -> None:
        self.assertIsNone(
            SaveZeroCleanser._media_id_from_image_url(
                "https://cdn.example/image.jpg?"
                "ig_cache_key=402448108805393760318360548218221404"
            )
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
            cleanser2._captured_unsave_template = None
            cleanser2._load_graphql_cache()
            self.assertIsNotNone(cleanser2._captured_unsave_template)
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

    def test_verify_api_unsave_state_confirms_post_disappeared_from_saved_grid(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.execute_script.return_value = True
            cleanser.driver.find_elements.return_value = []
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[MagicMock()])
            cleanser.is_login_page = MagicMock(return_value=False)

            with patch("cleaner.WebDriverWait") as wait:
                wait.return_value.until.side_effect = lambda condition: condition(cleanser.driver)
                self.assertEqual(
                    cleanser.verify_api_unsave_state("/p/example/"),
                    (True, True),
                )

            cleanser.driver.refresh.assert_called_once()

    def test_verify_api_unsave_state_rejects_post_still_in_saved_grid(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.execute_script.return_value = True
            cleanser.driver.find_elements.return_value = [MagicMock()]
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[MagicMock()])
            cleanser.is_login_page = MagicMock(return_value=False)

            with patch("cleaner.WebDriverWait") as wait:
                wait.return_value.until.side_effect = lambda condition: condition(cleanser.driver)
                self.assertEqual(
                    cleanser.verify_api_unsave_state("/p/example/"),
                    (True, False),
                )

    def test_verify_api_unsave_state_accepts_empty_collection_after_last_post(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            cleanser.driver = MagicMock()
            cleanser.driver.current_url = (
                "https://www.instagram.com/user/saved/all-posts/"
            )
            cleanser.driver.execute_script.side_effect = [
                True,
                "Start Saving\nSave photos and videos to your collection.",
                "Start Saving\nSave photos and videos to your collection.",
            ]
            cleanser.driver.find_elements.return_value = []
            cleanser.selector_engine.find_all_elements = MagicMock(return_value=[])

            with patch("cleaner.WebDriverWait") as wait:
                wait.return_value.until.side_effect = lambda condition: condition(
                    cleanser.driver
                )
                self.assertEqual(
                    cleanser.verify_api_unsave_state("/p/last-post/"),
                    (True, True),
                )

            cleanser.driver.refresh.assert_called_once()

    def test_ui_mode_clicks_remove_and_confirms_save_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            remove_button = MagicMock()
            save_button = MagicMock()
            cleanser.driver = MagicMock()
            cleanser.wait_for_modal_open = MagicMock()
            cleanser.jitter_sleep = MagicMock()
            cleanser.safe_click = MagicMock()
            cleanser.close_modal = MagicMock()
            cleanser.selector_engine.find_element = MagicMock(
                side_effect=[None, remove_button, save_button]
            )

            with patch("cleaner.WebDriverWait") as wait:
                wait.return_value.until.side_effect = lambda condition: condition(
                    cleanser.driver
                )
                self.assertTrue(cleanser.process_post_modal("/p/example/"))

            cleanser.safe_click.assert_called_once_with(
                remove_button, description="Remove Bookmark Button"
            )
            self.assertEqual(cleanser.cleared_count, 1)
            cleanser.close_modal.assert_called_once()

    def test_graphql_response_requires_data_without_errors(self) -> None:
        self.assertTrue(
            SaveZeroCleanser._is_successful_graphql_response(
                {"status_code": 200, "json": {"data": {"unsave": {"status": "ok"}}}}
            )
        )
        self.assertFalse(
            SaveZeroCleanser._is_successful_graphql_response(
                {"status_code": 200, "raw": "<html>Page Not Found</html>"}
            )
        )
        self.assertFalse(
            SaveZeroCleanser._is_successful_graphql_response(
                {"status_code": 200, "json": {"errors": [{"message": "failed"}]}}
            )
        )
        self.assertFalse(
            SaveZeroCleanser._is_successful_graphql_response(
                {"status_code": 200, "json": {"data": {}}}
            )
        )

    def test_unavailable_media_graphql_error_is_recognized(self) -> None:
        self.assertTrue(
            SaveZeroCleanser._is_unavailable_media_response(
                {
                    "status_code": 200,
                    "json": {
                        "errors": [
                            {
                                "code": 2031001,
                                "description_raw": "Sorry, the media is no longer available",
                            }
                        ]
                    },
                }
            )
        )
        self.assertFalse(
            SaveZeroCleanser._is_unavailable_media_response(
                {"status_code": 200, "json": {"errors": [{"message": "Other error"}]}}
            )
        )

    def test_unsave_capture_rejects_unrelated_post_requests(self) -> None:
        self.assertTrue(
            SaveZeroCleanser._is_unsave_graphql_request(
                {
                    "url": "/api/graphql/",
                    "body": "fb_api_req_friendly_name=PolarisAPIUnsavePostMutation&media_id=123",
                },
                "123",
                "AbC",
            )
        )

    def test_capture_live_unsave_template_replaces_identifiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cleanser = self._make_cleanser(Path(tmpdir) / "cache.json")
            request = {
                "type": "xhr",
                "url": "/api/graphql/?media_id=123",
                "headers": {"x-ig-app-id": "936619743392459"},
                "body": (
                    "fb_api_req_friendly_name=PolarisAPIUnsavePostMutation"
                    "&media_id=123&shortcode=AbC"
                ),
            }
            mock_driver = MagicMock()
            mock_driver.execute_script.side_effect = [None, [request]]
            cleanser.driver = mock_driver
            cleanser.safe_click = MagicMock()
            cleanser.process_post_modal = MagicMock(return_value=True)
            cleanser._save_graphql_cache = MagicMock()

            self.assertTrue(
                cleanser.capture_live_unsave_template(
                    MagicMock(), "https://www.instagram.com/p/AbC/", "AbC", 123
                )
            )
            self.assertEqual(
                cleanser._captured_unsave_template["url"],
                "/api/graphql/?media_id={MEDIA_ID}",
            )
            self.assertIn("media_id={MEDIA_ID}", cleanser._captured_unsave_template["body"])
            self.assertIn("shortcode={SHORTCODE}", cleanser._captured_unsave_template["body"])
        self.assertFalse(
            SaveZeroCleanser._is_unsave_graphql_request(
                {
                    "url": "/ajax/bulk-route-definitions/",
                    "body": "operation=unsave&media_id=123",
                },
                "123",
                "AbC",
            )
        )
        self.assertFalse(
            SaveZeroCleanser._is_unsave_graphql_request(
                {
                    "url": "/api/graphql/",
                    "body": "query=PolarisPostActionLoadPostQueryShortcodeQuery&media_id=123",
                },
                "123",
                "AbC",
            )
        )

    def test_invalid_cached_endpoint_is_discarded(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "cache.json"
            cleanser = self._make_cleanser(cache_path)
            cache_path.write_text(
                '{"url":"/ajax/bulk-route-definitions/","headers":{},"body":"x"}',
                encoding="utf-8",
            )

            cleanser._load_graphql_cache()

            self.assertIsNone(cleanser._captured_unsave_template)
            self.assertFalse(cache_path.exists())


if __name__ == "__main__":
    unittest.main()
