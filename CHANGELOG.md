# Changelog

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
