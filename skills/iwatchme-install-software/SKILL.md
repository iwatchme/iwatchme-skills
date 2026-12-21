---
name: iwatchme-install-software
description: Install, adopt, or audit machine-level macOS software in the chezmoi-managed dotfiles repo (Brewfile.common, Brewfile.mac-pro, Brewfile.mac-air, mise). Use when the user asks to install a macOS app, CLI tool, language runtime, or global npm CLI, or to check undeclared software. Do not use for project-local dependencies or config-only edits.
---

# Install Software

Install machine-level macOS software into `chezmoi + Homebrew Bundle + mise`, verify it locally, commit only the related files, and push `main`.

## Source of Truth

Resolve the repo path and current profile once before running commands:

```bash
SRC="$(chezmoi source-path)"
PROFILE="$(chezmoi execute-template '{{ .profile }}')"
```

- `$SRC` is normally `~/.local/share/chezmoi`. Do not edit archived Nix directories (`~/Documents/dotfiles*`) or run `darwin-rebuild` / `rebuild.sh`.
- `$PROFILE` must be `mac-pro` or `mac-air`.

## Scope

Infer scope from the user's request:

- Both Macs / shared / `common`: `$SRC/Brewfile.common` or `$SRC/dot_config/mise/config.toml`.
- This Mac only / `mac-pro` / `mac-air`: `$SRC/Brewfile.$PROFILE`.
- Temporary / do not sync: install locally only and skip repo edits.

If scope is unclear, ask briefly: `放 common、仅 <profile>，还是临时安装？`

## Choose Provider

Keep the existing provider if already declared. Otherwise use:

- Language runtimes, versioned dev tools, and global npm CLIs: `mise` in `$SRC/dot_config/mise/config.toml` with a **pinned exact version** (never `latest`; prefer native registry / `aqua:`, else `npm:<pkg>`).
- GUI macOS apps: Homebrew Cask in `$SRC/Brewfile.common` or `$SRC/Brewfile.$PROFILE`. Check `brew info --cask <name>` first and skip casks marked `Disabled`.
- General CLI tools: Homebrew formula in `$SRC/Brewfile.common` or `$SRC/Brewfile.$PROFILE`. Add `tap` only when required.
- Mac App Store-only apps: `mas "<Name>", id: <numeric-id>`.
- Unavailable in Homebrew/MAS (or disabled cask): document in `$SRC/README.md` under `Manual Install List` (`Common` or `<profile> Only`) with the reason/source. Never auto-run untrusted `curl | sh` installers.
- Project-local dependencies: use the project's own package manager; do not add them here.

Use canonical package identifiers, not display names.

## Workflow

1. Check `git -C "$SRC" status` and `git -C "$SRC" branch --show-current` (confirm it is `main`). Stop if the target file already has uncommitted user edits; do not overwrite unrelated changes.
2. Check if the software is already installed or declared in `$SRC/Brewfile.common`, `$SRC/Brewfile.$PROFILE`, and `$SRC/dot_config/mise/config.toml`:
   - Already installed and managed by the right provider, just undeclared: add the declaration only (do not reinstall).
   - Manually installed `.app` matching a non-`.pkg` cask: run `brew install --cask --adopt <cask>`.
   - `.pkg` casks do not support `--adopt` and may prompt for an admin password; handle interactively if needed.
3. Confirm with the user before proceeding if there are ambiguous names, disabled casks, paid App Store items, App Store login issues, system extensions, privileged installers, or unknown taps.
4. Update only the target file without duplicates:
   - Brew/Cask/MAS: edit `$SRC/Brewfile.common` or `$SRC/Brewfile.$PROFILE`.
   - `mise`: run `mise use -g <tool>@<exact-version>`, then `chezmoi re-add ~/.config/mise/config.toml` (or edit `$SRC/dot_config/mise/config.toml` directly).
5. Apply and verify:
   - Run `chezmoi apply` (triggers `run_onchange_after_sync.sh.tmpl`, which runs `brew bundle install --no-upgrade` on `Brewfile.common` and, when non-empty, `Brewfile.$PROFILE`, followed by `mise install`).
   - Note: `run_onchange_after_sync.sh.tmpl` checks `profile` against `machine_model` (`Mac16,12` for `mac-air`, `MacBookPro18,2` for `mac-pro`) and requires `/opt/homebrew/bin/brew`. If it fails on profile/hardware mismatch, a new Mac model, or missing Apple Silicon Homebrew, stop and report that explicitly instead of treating it as a package install failure.
   - If interactive password or App Store login is needed, install manually first, verify with `(cat "$SRC/Brewfile.common"; echo; cat "$SRC/Brewfile.$PROFILE") | brew bundle check --no-upgrade --file=-`, then run `chezmoi apply`.
   - Verify the binary, App, or `mise ls` entry works.
6. Commit and push only related files:
   - Run `git -C "$SRC" diff --check`.
   - Stage only the changed manifest/doc file(s). Preserve the user's Git author identity and use `feat(software): add <name> via <provider>` as the subject.
   - Include exactly one `Co-authored-by` trailer for the agent performing the work in every commit. For Codex, use `Co-authored-by: Codex <267193182+codex@users.noreply.github.com>`. For other agents, use their documented or user-configured name and email. If unknown, ask before committing. Never guess or use another agent's identity.
   - Supply the trailer as a separate `-m` paragraph unless the client adds it automatically. Before pushing to `origin main`, run `git -C "$SRC" log -1 --format=%B | git interpret-trailers --parse`. If the expected agent attribution is missing, incorrect, or duplicated, stop and report the issue without pushing.
7. Report scope, provider, changed file(s), verification result, commit, agent co-author, and push result. If any step fails, stop before committing or pushing and show the error.

## Audit Mode

When asked to find undeclared software, compare installed items against the merged Brewfiles for this machine and `dot_config/mise/config.toml`:

```bash
(cat "$SRC/Brewfile.common"; echo; cat "$SRC/Brewfile.$PROFILE") | brew bundle check --no-upgrade --file=-
(cat "$SRC/Brewfile.common"; echo; cat "$SRC/Brewfile.$PROFILE") | brew bundle cleanup --file=-
```

Also inspect `mas list`, `mise ls`, and `npm ls -g --depth=0`. Never pass `--force` to `brew bundle cleanup`. List differences and let the user classify each as `common`, `$PROFILE`, or ignore.

## Boundaries

- Never auto-delete installed software (`cleanup --force` is forbidden) unless the user explicitly asks to uninstall.
- Never commit secrets, credentials, API tokens, app data, caches, backups, or runtime files.
- Never add `skills/` or global `AGENTS.md` / `CLAUDE.md` to the dotfiles repo.
