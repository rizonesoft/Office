# Skill Layout Checklist

Use this checklist whenever adding or changing a skill. Claude Code (`.claude/`) and Antigravity (`.agents/`) are the repository's two writers, each loading its own native skill and rule folders.

## Skill (`.agents/skills/` and `.claude/skills/`)

- [ ] Skill lives in `.agents/skills/<skill-name>/` and `.claude/skills/<skill-name>/` as real directories, not symlinks.
- [ ] `SKILL.md` exists with `name` and `description` frontmatter, `name` matching `<skill-name>`.
- [ ] Long docs live in `references/`, executable helpers in `scripts/`, assets in `assets/`.

## Rules

- [ ] Repo-wide durable instructions are in `AGENTS.md`.
- [ ] Claude Code wiring is in `CLAUDE.md` and `.claude/rules/`.
- [ ] Antigravity wiring is in `GEMINI.md`, `.agents/rules/`, and `.agents/hooks.json`.
- [ ] Markdown reference checklists live in `docs/` or a skill's `references/`.
