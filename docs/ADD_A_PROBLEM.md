# Add a problem to Loop Tutor

You can ask Codex, “Add **Number of Islands** to my Loop Tutor graph pack. Use the solution I already wrote, add a small grid walkthrough, and check the result.” Share a LeetCode link or your code when the problem or preferred approach is unclear. Codex can follow the [lesson pack skill](../skills/loop-lesson-pack/SKILL.md).

To add one yourself, open a JSON file in `packs/`. Choose an existing pack or copy [the trail example](../packs/trail.json) to start a new one. Add one object to its `lessons` array. Give the new lesson a unique, lowercase, hyphenated `id`. Keep existing IDs when editing a lesson so your saved progress stays with it.

Each Python lesson needs these fields.

| Field | What to write |
| --- | --- |
| `title`, `topic`, `problem` | A short name, a useful category, and the question in plain language |
| `code` | A complete, simple LeetCode style `class Solution` with the expected method, parameters, and return value |
| `sections` | A few steps with a title, a short explanation, and the first 1-based line number in `code` |
| `tests` | Inputs in method parameter order and the expected return value |
| `walkthrough` | Optional frames showing how one example changes, with a title, diagram, and inclusive code line range |

Add a normal example, an edge case, and a case that catches a likely mistake. Work out expected answers independently from the reference code. For graph or grid problems, a short frame for each BFS layer or DFS visit can help. Keep the solution itself small. The [trail pack](../packs/trail.json) shows the exact JSON shape.

From the folder containing `loop.py`, validate and preview the pack.

```sh
python3 loop.py --validate-pack packs/your-pack.json
python3 loop.py --offline --pack packs/your-pack.json
```

Validation checks structure without running the code. When you trust the reference solution, open the problem, type `use` and press Enter to copy it into a draft, then type `r` and press Enter to run the local cases. For your own practice, press `x` and Enter to start with a blank method again. Your previous draft is backed up.

At the home screen, press `+` to choose another JSON pack. Your drafts and progress are stored locally. Adding a portable pack does not update the separate built-in 150-problem library or the web and iOS apps. Those use the main Loop curriculum and its release process.
