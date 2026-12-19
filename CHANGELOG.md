# Changelog

All notable changes to SaveZero will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-09

### Added
- **Chrome Extension:** "Continue Cleanup" and "Start New Cleanup" buttons for better workflow control
- **Chrome Extension:** Context-aware status messages that explain what happened and what to do next
- **Chrome Extension:** Automatic state clearing when empty collection is detected
- **Chrome Extension:** Logout detection with automatic state cleanup for shared computer safety
- **Chrome Extension:** User change detection - unchecks confirmation when different Instagram user logs in
- **Chrome Extension:** Temporary tab cleanup to prevent memory leaks when opening Saved page

### Changed
- **Chrome Extension:** Cleanup always starts with fresh 0/0 counts (no stale data from previous runs)
- **Chrome Extension:** Improved completion messages: differentiates between no posts processed, some removed, and all skipped
- **Chrome Extension:** Enhanced "Open Saved in a new tab" error handling with logout detection
- **Chrome Extension:** Individual post status messages are clearer: "Post removed successfully" vs "Post was already unsaved"

### Fixed
- **Chrome Extension:** State persistence issues - old counts no longer show after page refresh
- **Chrome Extension:** Stale counts displaying after cleanup completion
- **Chrome Extension:** Checkbox behavior on shared computers - now unchecks when user changes
- **Chrome Extension:** Username caching removed for privacy on shared computers

## [0.2.0] - 2026-12-08

### Added
- Live `/api/graphql` capture, caching (`~/.savezero_graphql_cache.json`), and replay for API mode
- Experimental Chrome extension (`extension/`) with Standard, Fast (~1,800/hr), and Aggressive (~2,400/hr) speed modes, desktop notifications, and multi-strategy Open Saved detection
- Unit tests (`tests/test_savezero.py`) and GitHub Actions CI workflow
- GitHub Pages landing page (`index.html`), `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, and issue templates

### Changed
- Replaced retired REST unsave endpoints with `PolarisAPIUnsavePostMutation` GraphQL replay and self-healing token re-capture
- Updated Python requirement to `>=3.10` across docs, packaging, and CI
- Fixed `finally:` cleanup bug after DevTools reconnects and deduplicated driver recovery helpers
- Hardened empty-collection handling and updated README/extension documentation

## [0.1.0] - 2026-09-20

### Added
- Enhanced features and documentation improvements
- `--url` CLI option for custom saved collection URLs
- Improved shortcode extraction for flexible URL path structures

### Changed
- Updated README with additional usage examples
- Improved help text with URL examples

## [0.0.3] - Earlier

### Added
- Improved launcher setup and usage documentation
- Better cross-platform support for Windows and Unix systems

## [0.0.2] - Earlier

### Fixed
- Packaging and runtime reliability improvements

## [0.0.1] - Initial Release

### Added
- Initial SaveZero implementation
- Dual execution modes (API and UI)
- Self-healing browser recovery
- Tiered milestone throttling
- Dynamic selector resolution
- Zero-credential authentication via Chrome profile
- Cross-platform launcher scripts (run.bat, run.sh)
- Basic documentation

[Unreleased]: https://github.com/mvrao94/savezero/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/mvrao94/savezero/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/mvrao94/savezero/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mvrao94/savezero/releases/tag/v0.1.0
