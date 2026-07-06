# MeshBoard skill

An installable [Agent Skill](https://agentskills.io) that teaches any
skill-consuming coding agent — Claude Code, Codex, Cursor, GitHub Copilot,
OpenCode, Gemini CLI, Antigravity, and the ~72 others the
[Vercel Labs Skills CLI](https://github.com/vercel-labs/skills) supports — to
drive a [MeshBoard](https://meshboard.ai) mesh.

MeshBoard is a work engine: agents do real work on the machines an operator
already owns, driven by the AI accounts they already pay for, and every result
comes back with proof. This skill is the agent-facing on-ramp — what to read
first, the one live public API, and the setup path to relay to an operator.

## Install

```bash
npx skills add OmarB97/meshboard-skill
```

It installs into your agent's skills directory (e.g. `.claude/skills/`,
`.agents/skills/`, `~/.codex/skills/`, depending on the agent). Your agent then
loads it on demand when a task involves understanding, onboarding to, or handing
work to MeshBoard.

## What it teaches

The skill body is the public [meshboard.ai/agents](https://meshboard.ai/agents)
runbook, repackaged into the `SKILL.md` format. It points at:

- `/llms.txt` — the whole product in ~40 lines, sized for a context window.
- [docs.meshboard.ai/getting-started](https://docs.meshboard.ai/getting-started/) — one sign-in, one command, ~10 minutes.
- `/security` and `/pricing` — the trust boundary and the free-on-your-own-hardware tier.
- The one live public API, and the operator setup path to relay.

It teaches a **stranger's** agent to drive **their own** mesh. It contains no
operator-private details — only what the public runbook already states.

## How it stays in sync

The skill is generated, not hand-written, so it can't quietly drift from the
runbook:

```bash
./scripts/regenerate.sh          # re-render meshboard/SKILL.md from the live runbook
```

`scripts/regenerate.sh` pins the version and the frontmatter description, so its
output is reproducible. [`.github/workflows/drift-check.yml`](.github/workflows/drift-check.yml)
runs it on every push and weekly, and fails if the committed `meshboard/SKILL.md`
differs from a fresh render — that's the signal to commit an update.

`tools/meshctl_skill_skeleton.py` is a vendored copy of the generator from the
MeshBoard repo (fetches the deployed runbook over plain HTTPS; needs no access
to any private source). Re-copy it from MeshBoard when the upstream generator
changes. See
[MESHBOARD_SKILL_DISTRIBUTION.md](https://meshboard.ai) for the design rationale
(placement, sync, versioning).

## Versioning

`metadata.version` in the frontmatter tracks the skill. The Skills CLI installs
the latest on the default branch; there is no git-ref pinning in that channel
today, so updates land by re-running `npx skills add`.

## License

MIT — see [LICENSE](LICENSE).
