# iwatchme-skills

Reusable skills for clients that support Agent Skills. Each skill has its own entry point at `skills/<name>/SKILL.md`.

## Layout

```text
skills/
  iwatchme-technical-writing/
    SKILL.md
  iwatchme-deep-research/
    SKILL.md
  iwatchme-asset-registration/
    SKILL.md
    references/
  iwatchme-rss-subscribe/
    SKILL.md
    scripts/
    config.env.example
  iwatchme-install-software/
    SKILL.md
```

## Install

### Agent Skills clients

Add or clone this repository using your client's standard Agent Skills flow.

Example:

```bash
npx skills add git@github.com:iwatchme/iwatchme-skills.git
```

### Codex CLI

Copy the `skills/` directory into your Codex skills path, or install from a GitHub repo/path if your setup supports it.

Example repo/path:

```bash
--repo iwatchme/iwatchme-skills --path skills/iwatchme-install-software
```

## Skills

- `iwatchme-technical-writing`: Technical article writing standards with anti-AI-style quality checks, four-layer review system, and polish mode. Can be used standalone or as a dependency of deep-research.
- `iwatchme-deep-research`: Three-phase deep research workflow (local scan → explore & dump → offline writing + quality review). Depends on `iwatchme-technical-writing` for writing standards and quality checks.

- `iwatchme-asset-registration`: Classify asset registers using the national standard and prepare reviewed Shanghai asset-system imports using supplied templates.
- `iwatchme-rss-subscribe`: Find and verify RSS, Atom, YouTube, and RSSHub feeds, then add them to NetNewsWire.
- `iwatchme-install-software`: Install, adopt, or audit machine-level macOS software in the `chezmoi` + `Homebrew Bundle` + `mise` dotfiles repo.
