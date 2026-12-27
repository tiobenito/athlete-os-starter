# Migrations

Follow migrations deliberately in version order; an update is not authorization to modify local settings, credentials, data, or external effects. For a 0.2.0 install moving to 0.3.0, see [0.2.0 → 0.3.0](0.2.0-to-0.3.0.md). Keep review-only until current tests and explicit setup verification pass.

## Previous versions

This folder holds migration notes: plain markdown files that Claude reads and applies when updating your kit between versions. They are not scripts. Each note is a short, human-readable list of what changed and what you (or Claude, on your behalf) need to do about it.

## Naming convention

Each file is named `<from>-to-<to>.md`, using the versions from `VERSION` and `CHANGELOG.md`. For example, `0.1.0-to-0.2.0.md` covers moving a kit from version 0.1.0 to version 0.2.0.

## How Claude should apply these

When updating your kit to a new version, Claude reads every migration note whose range falls between your current `VERSION` and the target version, in order, and applies each one. For example, updating from 0.1.0 to 0.3.0 would apply `0.1.0-to-0.2.0.md` and then `0.2.0-to-0.3.0.md`, in that order, even though you never explicitly asked for the 0.2.0 stop along the way.

Most notes only require you to know something changed. Some ask Claude to run a one-time command (like untracking a file) or move something to a new location. None of them touch your training data, your vault, or your credentials unless the note says so explicitly.

## Current notes

- [0.1.0-to-0.2.0.md](0.1.0-to-0.2.0.md)
