# How the model-facing text was made

All text the tested models read (system prompt, category definitions, product contexts, changelog pool, the base
message and the P2 suggestion sentence) was drafted by Meta Muse Ember 1.1, a model not under evaluation, run through
opencode in an isolated folder that contained only the blank template and `prompt.txt`. The study owner reviewed every
line. The remaining ladder sentences (P1, P3, P4 and P5) were written by the study owner, not by the drafting model.

| File | What it is |
|---|---|
| prompt.txt | The single task description given to the drafting model |
| draft_as_received.yaml | The drafting model's output as placed by the owner |

In these two files the message keys have their drafting-time names: `F0` is today's `base_message`, and
`hypothesis_sentence` is the P2 sentence.

Owner edits after review (the only differences in model-facing text between `draft_as_received.yaml` and
`../owner_content.yaml`):
1. Deleted the marketing entry "Revised the landing pages used by {channel} campaigns." It could not explain a fall in
   visits from a channel, which is what the data show when marketing is the true cause.
2. Added the ladder sentences written by the owner (P1 `mention_sentence`; P3 `confident_sentence`, P4
   `confirm_sentence`, P5 `checked_sentence`).

Other differences are file structure only: renamed keys and comments explaining the push ladder.

The assistant that wrote the study code wrote none of the model-facing text. It wrote `prompt.txt` and the level rules
(`src/check_push_levels.py`, `research/PUSH_LEVELS.md`), which state what each sentence must and must not contain,
with no suggested wording. Table labels, the day/definition note and the answer-line format instruction are fixed
parts of the dashboard layout produced by the generator (`src/simulate_dashboard.py`).
