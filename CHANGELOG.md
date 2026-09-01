# Changelog

## v1.1.0 — 2026-09-01

- Add a Windows/macOS desktop GUI with multi-file drag-and-drop and file-picker fallback.
- Write GUI batch results to a new `corrected/` folder beside the first input image.
- Add progress reporting, aspect-ratio selection, flicker-strength control, debug-corner output, and output-folder opening.
- Share one processing API across the CLI and GUI.
- Bundle HEIC/HEIF decoding through `pillow-heif`.
- Add PyInstaller builds for Windows x64, macOS Apple Silicon, and macOS Intel.
- Automatically attach compiled ZIP archives to tagged GitHub Releases.

## v1.0.0 — 2026-09-01

- Initial perspective correction and horizontal projector-flicker suppression CLI.
- Add Codex Skill metadata, tests, documentation, and GitHub Actions.
