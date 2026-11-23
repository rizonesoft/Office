# Agent Skills and Rules Structure

Claude Code (`claude`) and Google Antigravity (`agy`) are this repository's writers. Claude Code loads its skills from `.claude/skills/` and rules from `.claude/rules/`; Antigravity loads its native skills from `.agents/skills/` and always-on rules from `.agents/rules/`, with `.agents/hooks.json` wiring its campaign Stop hook. The reviewer `.conclave/reviewers.toml` routes to reviews through the Codex CLI (`scripts/review-dispatch.py`), reading the prompt it is given rather than any skill.

## Skill Location

Skills live under `.claude/skills/<skill-name>/` (Claude Code) and `.agents/skills/<skill-name>/` (Google Antigravity):

```text
.claude/skills/<skill-name>/   # Claude Code
.agents/skills/<skill-name>/   # Google Antigravity
  SKILL.md
  references/
  scripts/
  assets/
```

- `SKILL.md` is required.
- `references/` is standard Agent Skills structure for longer documentation.
- `scripts/` is for executable helpers.
- `assets/` is for templates or resources.
- Skills are real files, never symlinks.

## Naming and placement

- Name a skill for its capability, not with a project namespace prefix. Project-specific routing context belongs in the description and instructions, where it is read on demand, rather than in the name, which is paid for in the always-on catalog by every session.

## Rules

Use the word "rules" carefully:

- Durable project behavior belongs in `AGENTS.md`.
- Claude Code wiring belongs in `CLAUDE.md` and `.claude/rules/`; Antigravity wiring belongs in `GEMINI.md`, `.agents/rules/`, and `.agents/hooks.json`.
- Markdown checklists or rule references belong in a skill `references/` folder or in `docs/`.

## Adding a New Skill

1. Create real `SKILL.md` files (never symlinks) under `.claude/skills/<skill-name>/` (for Claude Code) and `.agents/skills/<skill-name>/` (for Antigravity, with Antigravity tool names and `--writer agy`).
2. Keep the `name` field equal to `<skill-name>`, using lowercase letters, numbers, and hyphens only.
3. Name the skill for the capability, not the project namespace (`authoring-skills`, `local-tool-safety`, `process-todo-section`).
4. Keep `description` specific enough for automatic selection.
5. Put long checklists in `references/`.
6. Update `AGENTS.md` if the skill changes project behavior.
7. Validate the skill files, their references and their frontmatter.

## Current Skills

| Skill | Path |
| ----- | ---- |
| `local-tool-safety` | `.claude/skills/local-tool-safety/`, `.agents/skills/local-tool-safety/` |
| `authoring-skills` | `.claude/skills/authoring-skills/`, `.agents/skills/authoring-skills/` |
