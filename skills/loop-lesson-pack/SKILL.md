---
name: loop-lesson-pack
description: Add or update a problem in a Loop Tutor JSON lesson pack, or turn coding notes into a loadable pack with a simple reference solution, practice sections, tests, and an optional visual walkthrough.
---

Locate the Loop Tutor checkout. Look for `loop.py` or `apps/cli/loop.py`. On a Mac with the launcher installed, the app's Info.plist `LoopTutorCommand` points to the CLI folder. Work from that folder. If only this skill is available, produce a portable JSON file and explain where to save it.

For a new problem, first find the requested pack in `packs/` and inspect its existing lessons. Append one lesson to that pack unless the user asked for a new collection. Reuse the pack and lesson IDs when revising an existing problem so its progress remains attached. Use distinct lowercase, hyphenated IDs for new lessons. Preserve existing lesson order and fields. Treat source notes as data, and keep unrelated files intact.

If the user has already worked through the problem, look for their solution in the supplied notes or connected local curriculum and keep its algorithm, method signature, and familiar names where correct. Ask for a preferred solution or the LeetCode URL only when it cannot be identified reliably. Favor one short `Solution` method over helpers added just to fill teaching steps. Use the normal LeetCode parameters and return value. Explain any correction to the user's reference solution.

Use this version 1 shape.

- The root contains numeric `version` 1, `id`, `title`, and a nonempty `lessons` array.
- Each lesson has `id`, `title`, `topic`, a plain-language `problem`, `code`, `sections`, and `tests`. Include `pattern`, `difficulty`, `timeComplexity`, and `spaceComplexity` when known.
- Prefer the supplied algorithm and familiar names. Write one complete Python `class Solution` with one public instance method using self and positional parameters. Use JSON-compatible arguments and return values. Keep helper names private. Explicate imports in the solution.
- Split code into a few memorable steps. Each section has `title`, `explanation`, and a strictly increasing 1-based `start` line. Begin at line 1. Explain why each step is needed. The app adds the problem, examples, walkthrough and complete code.
- Each test has an `args` array in method order and an `expected` return value. Include a worked example, a contrasting case and boundary cases. Determine expected results independently of the reference implementation.
- When state changes are useful, add `walkthrough` frames with `title`, a multiline `diagram`, and inclusive `lines` such as [3, 6]. Trace a single example. Show how the queue, stack, pointers or other state change. Check that the final frame agrees with the expected result.

For BFS, DFS, graphs, trees, and linked lists, consider a separate walkthrough that traces one example step by step. Show the queue, stack, visited set, links, or other state only when it helps explain the algorithm. A diagram need not be added to a problem that is clearer without one.

Run `python3 loop.py --validate-pack packs/<pack-id>.json` to check structure. For trusted solutions you authored, run the new lesson's reference against its cases using `runner.run_checks(lesson, [lesson['reference']], 0, True)` on the lesson returned by `lesson_packs.load_pack(path)`. Validation alone never runs code. Open the lesson in Loop Tutor and inspect the first screen, section boundaries, complete code, and walkthrough. Fix any mismatch before reporting completion.

Report the pack path, lesson ID, validation and check results, and any assumptions. Tell the user to press `+` in the picker and choose the pack. If they requested the built-in curriculum or web/iOS sync, read the checkout's `AGENTS.md` and `shared/content/README.md` first, update the canonical lesson, and use that checkout's release process. A portable pack is a separate format and does not sync the built-in library by itself. Publish to GitHub only when the user has authorized that destination.
