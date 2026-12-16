# /pre-compact § Automatic trigger — the figures, moved, with the copy's edits, out of `../SKILL.md`

**Not read on a run** (the model-facing text reports a shown context total, so the body the AUTO line loads through the Skill tool, and the `invoked_skills` re-injection after each compaction, must not state the real compaction point or the headroom). A maintainer changing the headroom reads this file; the SKILL.md wins a disagreement.

## From § Automatic trigger, the hook bullet (the sentences it no longer carries)

When the tokens left before the compaction point fall to 30,000 or fewer, it puts … never a reply ending on "next I will …"; low remaining context is never a reason to end the turn, since a step handed to a helper runs in the helper's own context and only its brief and its report land here. The size is the newest main-chain reply's usage in the transcript; the compaction point is `compact_threshold` from the status-line file.

## From § Automatic trigger

- **Why 30,000:** the save's own cost, measured 2026-10-13 over the 46 `/pre-compact` runs in this project's transcripts (command to the end of its turn): min 3,509, median 8,422, max 23,629 tokens. 30,000 is about 96% of a 727,000 compaction point; it does not always cover the save, because the reading moves one model call at a time and lags by the tool results since then: replayed over this project's transcripts, a median-cost save misses on ~10% of crossings, the largest on ~41% (40,000 -> ~6%, 50,000 -> ~3.5%). The design runs close to the compaction. A save the compaction still cuts off costs its own tokens and nothing else: `/post-compact` finds no fresh bank and rebuilds in full. `AUTO_PRECOMPACT_HEADROOM` in the settings env block moves it.

## From § Automatic trigger, the switch bullet

, with the headroom at 30,000;

## Revisit

- *(Done 2026-10-13, at 46 uses: `/post-compact` now starts from a FRESH bank — `scripts/post-compact-recovery-index.py`'s `bank` field — confirming the block's items instead of searching from nothing; it still reads every owner record in the window.)* With the fleet switch on, every session's fires count toward five, but only a fire followed by an AUTOMATIC compaction (a manual `/compact`, or none, tests nothing about the headroom); read each fire as it lands and show it to the owner: the fire reading from `auto-precompact-fires.jsonl`, the margin when the bank LANDED from the transcript's usage on the record that writes it, whether the compaction after it cut the bank off, and how much work came after the bank (the last main-chain usage before the compaction less the bank's: what the recovery still rebuilds without it; on an automatic compaction this is close to the landing margin seen from the other side, off by the threshold minus that last reading, which takes either sign (+674 at the first fire; -1,150 at one 2026-10-13 automatic compaction whose last reading overshot the threshold), so a wider margin buys safety with an older bank). The first fired 2026-10-13T19:11:14Z at 21,537 left; its bank landed at 19:11:47Z with 13,836 left and was intact at the compaction 34 minutes later, with 13,162 tokens of work after it. One cut off ⇒ raise the headroom; every bank among the five landing with more than 20,000 to spare ⇒ lower it. Both are set (headroom 30,000, fleet switch on); only those two evidence rules reopen the headroom. ⛔ **The first cut-off did NOT raise it:** one fire landed 7,489 tokens past the point (one step jumped 46,122, a path-scoped rules file loading), and the headroom stayed at 30,000: a missed save loses nothing the recovery cannot rebuild, it only costs more. So a cut-off is a COUNT, not a trigger: past-point fires and no-save recoveries are tracked and shown to the owner at the re-check.
