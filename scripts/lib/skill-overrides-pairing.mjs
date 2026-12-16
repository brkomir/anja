// The expert agent <-> settings.json skillOverrides pairing — ONE home for the model-invoked set and
// the pairing predicate. Readers: scripts/generate-expert-agents.mjs (both modes),
// a unit test (which adds the harness-state and key-exists checks on top),
// and two more unit tests.
// Before this module each reader held its own copy of the set, tied only by a "mirror of" comment.

import { readdirSync } from "node:fs";

// Experts the model invokes through the Skill tool;
// a user-invocable-only skill cannot be invoked that way, so these must stay visible.
// None in this copy: add a name here when an expert is meant to be invoked by the model.
export const MODEL_INVOKED_EXPERTS = new Set([]);

// Files in .claude/agents/ that REPLACE a harness built-in of the same name rather than define an
// expert: no skill, so nothing to hide. Readers drop these before pairing.
// None in this copy: add a name here (and in the three spellings below) when a file replaces a built-in.
// Three more spellings stay SEPARATE on purpose, each read against the live disk: generate-expert-
// agents.mjs `expectedOrphans`, skill-lint.mjs `BUILTIN_OVERRIDES` (a single-file script its self-test
// copies alone) and the smoke suite's arm. A name added here alone reds them; deriving them from
// this set lets a new orphan through every vitest file (measured 2026-12-04).
export const BUILTIN_AGENT_OVERRIDES = new Set([]);

/** The EXPERT agent names in an agents dir: each *.md that is not a `_` shared file (the primer) and not a
 *  replaced built-in. The one copy of that rule; every reader that pairs or checks experts calls it. */
export function expertAgentNames(agentsDir) {
  return readdirSync(agentsDir)
    .filter((f) => f.endsWith(".md") && !f.startsWith("_"))
    .map((f) => f.slice(0, -3))
    .filter((n) => !BUILTIN_AGENT_OVERRIDES.has(n));
}

/** Pairing violations, one string per violation; empty = in step. */
export function pairingViolations(overrides, agents) {
  const out = [];
  for (const a of agents) {
    if (!MODEL_INVOKED_EXPERTS.has(a) && overrides[a] !== "user-invocable-only") out.push(`expert agent not hidden: ${a}`);
  }
  for (const [h, v] of Object.entries(overrides)) {
    if (v !== "user-invocable-only") continue;
    if (MODEL_INVOKED_EXPERTS.has(h)) out.push(`model-invoked expert hidden: ${h}`);
    if (!agents.includes(h)) out.push(`hidden name is not an expert agent (a command skill?): ${h}`);
  }
  return out;
}
