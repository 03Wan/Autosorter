# Changelog

## v2.0.3 — 2026-07-18

### Fixed

- Repeatedly launching Autosorter now restores the existing background window reliably.
- Single-instance locks and window wake-up signals now use the stable user-data directory instead of an environment-dependent temporary directory.

## v2.0.2 — 2026-07-18

### Fixed

- Replaced unsafe Windows native-message pointer handling with Qt's supported system-resize API, preventing a `QtCore.pyd` access-violation crash during workspace startup.
- Single-instance startup now detects and removes stale lock files left by a hard crash while continuing to protect a live Autosorter process.

## v2.0.1 — 2026-07-18

### Fixed

- The frameless workspace now opens within the usable desktop area, maximizes without covering the taskbar, and supports edge and corner resizing.
- Recommendation evidence now reports the actual rule condition, history statistics, or extension fallback rather than only a rule name.

### Changed

- Added an explicit AI analysis action in the workspace preview. AI results now include the selected folder, evidence scope, reason, and confidence.
- New default PDF rules classify into a generic PDF document folder; a PDF is no longer presented as a paper without content evidence.

## v2.0.0 — 2026-07-17

### Added

- Crystal-glass workspace shell with unified theme tokens, responsive navigation, Fluent iconography, and Windows 11 Mica support.
- Local-first document intelligence for common office, text, PDF, and image formats with bounded offline OCR.
- Smart storage governance for exact duplicates, large files, stale files, and empty folders in user-authorized roots.
- Version 2 automation rules with approval-first previews, action chains, immutable execution plans, and run auditing.
- Database schema v3 for privacy-safe file facts, governance findings, automation runs, and batch operation metadata.

### Changed

- Redesigned pending files, automation, settings, and inspector hierarchy around the selected light crystal direction.
- Extension settings now act as an exact whitelist, and settings persistence rolls back cross-store failures.
- Monitoring-root changes preserve queued files that remain inside a retained child root.

### Security and privacy

- Raw extracted document text remains in memory and is never stored in the database.
- Governance scans do not follow symlinks or Windows junctions and never leave explicitly authorized roots.
- Automation never overwrites existing files and permanent deletion is not available.

## v1.5.0 — 2026-07-17

### Added

- Redesigned workspace for scanning, reviewing, sorting, and batch operations.
- Rule editor, history improvements, onboarding, secure credential storage, and optional LLM recommendations.
- GitHub Releases update source with checksum and Authenticode verification.
- Windows release verification, dependency inventory, CI checks, and release tooling.

### Changed

- Replaced the application icon and refreshed README project links.
- Improved file watcher filtering, stability checks, logging, configuration safety, and database recovery.
- Moved the official repository and release workflow to GitHub.

### Removed

- Removed unused placeholder architecture modules and generated QA/build artifacts.

### Security and distribution

- The `v1.5.0` Windows binary is not Authenticode-signed because no signing certificate was available. Windows may display a SmartScreen warning, and Autosorter will not automatically install this unsigned update.
- For normal installation, download `Autosorter-windows-x64.zip`; it contains the executable, checksums, and all required license notices.
- API keys and private update tokens are stored in the operating-system credential store.
- Downloaded updates require HTTPS, a trusted host, SHA-256 verification, and a matching Windows Authenticode publisher before automatic installation.
- The Windows executable uses the GPL edition of PyQt6; the complete distribution includes the corresponding notices and license files.
