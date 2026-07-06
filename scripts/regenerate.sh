#!/usr/bin/env bash
# Regenerate meshboard/SKILL.md from the LIVE public runbook.
# The description is pinned here so regeneration is reproducible and the
# drift check is meaningful (SKILL.md = f(runbook, this pinned description)).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/meshctl_skill_skeleton.py \
  --runbook https://meshboard.ai/agents \
  --output-dir meshboard \
  --version 0.1.0 \
  --description "Teach a coding agent to drive a MeshBoard mesh: what to read first (llms.txt, getting-started, security, pricing), the one live public API, and the operator setup path to relay. Use when an agent needs to understand, onboard to, or hand work to MeshBoard — the work engine that runs agents on the operator's own machines and returns every result with proof."
echo "regenerated meshboard/SKILL.md"
