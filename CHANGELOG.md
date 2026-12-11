# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- The strength meter now recognises the 10,000 most common passwords,
  dictionary words (including substitutions like `p@ssw0rd`), years, keyboard
  runs, sequences and repeats. Passwords like `Password1!` and `Summer2024!`
  were rated "Strong" and are now "Weak". It runs offline with no new
  dependencies, in under a millisecond per keystroke.

### Fixed

- "Show" on an entry's password now reveals the password; for entries with a
  website it previously masked the website instead.
- Locking now destroys the entry detail page, and closed dialogs (entry editor,
  generator, change password, settings) are destroyed, so their secrets no
  longer stay in memory until the app exits.
- Creating a new key file can no longer overwrite an existing file, which would
  have locked out every vault using it.

## [1.0.0] - 2026-10-26

### Added

- Encrypted local vault: Argon2id key derivation and XChaCha20-Poly1305
  authenticated encryption (vault format version 1).
- Optional key file as a second unlock factor.
- Entries with title, username, password, website and notes; search.
- Generator for passwords, EFF passphrases, BIP39 seed phrases, PINs and hex keys.
- `keyhold gen` command-line generator.
- Clipboard auto-clear, excluded from Windows clipboard history and KDE Klipper.
- Auto-lock on inactivity and optional lock on minimise.
- Change master password / key file.
- Atomic saves with a `.bak` copy of the previous version.
