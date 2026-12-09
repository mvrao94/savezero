# Changelog

All notable changes to SaveZero will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2024-12-09

### Added
- Three-tier speed control: Standard (~760/hr), Fast (~1,800/hr), Aggressive (~2,400/hr)
- Visual warning system for Aggressive mode with red styling and hover tooltip
- Dynamic speed descriptions that update based on selection

### Changed
- Improved Fast mode from ~1,200/hr to ~1,800/hr
- Enhanced Aggressive mode with clearer visual warnings

### Fixed
- Fixed tooltip rendering with proper overflow handling
- Improved settings card spacing and visual hierarchy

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

[Unreleased]: https://github.com/mvrao94/savezero/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/mvrao94/savezero/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mvrao94/savezero/releases/tag/v0.1.0
