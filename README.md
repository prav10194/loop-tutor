# Loop Tutor

Practice a problem in small steps, write your answer beside the lesson, then compare it with a complete solution. Loop runs offline on macOS and Linux with Python 3.9+ and curses. No pip installs or API key required.

![Loop Tutor opens a lesson, edits a draft, compares answers and runs checks](docs/demo.gif)

## Why we built this

AI can give us a working solution in seconds. But reading the answer once rarely means we can write it ourselves the next day. When we were learning as kids, we often wrote things out again and again until they stuck. Coding patterns can be learned the same way.

Loop Tutor makes that practice easy to return to. Look at a solution, write it yourself in small sections, run it, and come back to the problem another day. You can use the reference as often as you need. With repetition, the steps become familiar, and eventually you recognize the pattern and know how to build the solution on your own.

## Install

Download [the ZIP](https://github.com/prav10194/loop-tutor/archive/refs/heads/main.zip) and unpack it. In the folder containing this file, run

```sh
python3 install.py
```

Start with `loop-tutor --offline`. If your shell cannot find it, use `~/.local/bin/loop-tutor --offline`. The installer writes one launcher pointing at this folder. Keep the folder in place, or rerun the installer after moving it. To uninstall, remove only that launcher. Your drafts and history stay in `~/.loop-tutor`.

## Try it in a minute

From the folder containing this file and `loop.py`, run

```sh
python3 loop.py --offline --theme dark --pack packs/trail.json
```

Choose **Arrays** and **Highest stop**. Read the example, then type `d` and press Enter to see the elevation change at each stop. Use `next` to step through it. Type `w` and press Enter. Your cursor starts in the blank method body.

Try this solution in the editor. The first line is already indented when typing.

```python
        height = best = 0
        for change in changes:
            height += change
            best = max(best, height)
        return best
```

Press **Fn + F5** to save and run the four checks. Press **Fn + F10** to save and return. For another attempt, type `x` and press Enter. `undo-reset` recovers the previous solution. Your history stays on this computer under `~/.loop-tutor`.

## Daily practice

The home screen counts problems with passing checks as solved. Reviewed counts problems you marked done without a passing check. Topic bars include both. A streak counts consecutive local days with a completion, including a streak ending yesterday. Review intervals start at one day and grow to 3, 7, 14 and 30 days after on-time or overdue practice. Repeating a problem on the same day counts once.

Use `dark`, `light`, `forest`, `dusk` or `terminal` at the lesson prompt to save your theme. Try `--theme dusk` for a single launch.

For custom colors, set `LOOP_TUTOR_PALETTE` to a JSON file path. For example, save `{"dark":{"search":215,"selection":153,"activeLine":236}}` and launch with `LOOP_TUTOR_PALETTE=colors.json python3 loop.py --offline --theme dark`. Use 256-color terminal indices from 0 to 255. Other keys are `background`, `text`, `error`, `success`, `heading`, `accent` and `muted`. The terminal theme keeps the native palette.

While typing, quotes and brackets close automatically. The editor highlights the active line and matching brackets. After a short pause, Loop stores a recovery copy beside the draft. Reopen the editor to recover interrupted work. Save or discard to clear the copy. An external draft change pauses recovery to protect both versions.

## Debugging and your own tests

Use `r` and press Enter to run your saved Python solution. The results show each displayed case's input, expected return, actual return, and any `print()` output. A failing case also shows its error and code line. This is a local test runner without an interactive breakpoint debugger. Printed output is limited to keep the terminal readable.

Use `a` and press Enter to add a test for the current Python problem. Enter a JSON array of method arguments, then a JSON expected return. For `highestStop(self, changes)`, enter `[[2,-1]]` and then `2`. Your test stays with that problem in a local `custom-tests.json` file and runs with the supplied cases next time you use `r`. It is not published to the shared problem database.

## Controls

| Action | Shortcut |
| --- | --- |
| Resume, daily revision, random problem | C, D, R on the home screen |
| Move down or up, first or last | j or k, gg or G |
| Search including reserved letters | / followed by text |
| Show shortcuts | ? in the picker, ? then Enter in a lesson |
| Comment or uncomment the current code line | Fn + F3 |
| Compare your draft with the reference | Fn + F9, then j or k to scroll and Esc to return |
| Choose a topic or problem | ↑ ↓ and Enter, or click a row |
| Load another JSON pack | + at the picker |
| Return to your last list | p then Enter |
| Return to topics | ← in the picker |
| Browse recent completions | Tab in the picker |
| Open the command menu | Fn + F1 |
| Write code | w then Enter |
| Run the saved solution | r then Enter |
| Change sections while editing | Click a step or use Fn + F7 and Fn + F8 |
| Switch between code and lesson | Fn + F4 |
| Save and run while editing | Fn + F5 |
| Save | Fn + F6 |
| Save and return | Fn + F10 |
| Leave with unsaved edits | Esc, then S to save, D to discard or Esc to keep editing |
| See a visual or the full solution | d or f then Enter |
| Quit at the lesson prompt | q then Enter |

Use the function keys alone if your keyboard sends them directly. Mouse clicks require a terminal with mouse reporting enabled. On Apple Terminal, check **View → Allow Mouse Reporting**. The sidebar appears at 110 columns × 24 rows. Use at least 132 columns for three panes. Try `--plain` for a numbered menu in a basic terminal. The inline editor accepts a full class ending with `.done` on its own line.

## Bring your own lessons

Copy [the example](packs/trail.json) to a new JSON file in `packs/`. Give the pack a unique ID. The picker scans that folder whenever you press **+**. Select the filename with Enter. No Finder dialog or app restart is needed. Use `--packs-dir PATH` to scan a different folder or `--pack PATH` to launch one file directly.

The standalone edition includes four original sample lessons. Try [Python fundamentals](packs/python.json), [SQL](packs/sql.json), [system design](packs/systems.json) or [arrays](packs/trail.json). The full checkout also opens the built-in problem library. Each pack keeps its own progress.

Set `language` on each lesson. Python is the default. SQL uses `sql`, a `tables` object mapping names to columns, one fixture object in each test's `args`, and expected rows in order. Run one read-only SQLite query. Written lessons use `notes`, a plain-text reference in `code`, and an `example`. Compare with Fn + F9, then enter `done` for self-review. Written answers never count as passing tests.

A pack has a numeric `version` of 1, a stable `id`, a `title`, and a nonempty `lessons` list. Use lowercase words or numbers separated by hyphens for IDs. Progress is keyed by pack ID and lesson ID. Reusing both resumes the same work.

| Lesson field | What to include |
| --- | --- |
| id, title, topic, problem | A stable ID, a name, a group and the question in plain language |
| code | For Python, a complete Solution class with one public instance method taking positional arguments |
| sections | Ordered objects with title, explanation and start. Use line numbers beginning at 1 |
| tests | Objects with args in method order and expected as a JSON return value |
| walkthrough | Optional frames with title, diagram and inclusive lines such as [4, 6]. Without frames, Loop displays test examples |
| pattern, difficulty, timeComplexity, spaceComplexity | Optional labels and complexity notes |

Python lessons compare JSON return values, including list order. Use ordinary strings, numbers, booleans, lists, objects and null. Special built-in tree decoding and in-place judging are outside this format. The starter gives you the class and method signature. Add your own imports as needed.

Validate the structure or preview the lesson without running any solution or writing progress.

```sh
python3 loop.py --validate-pack packs/trail.json
python3 loop.py highest-stop --pack packs/trail.json --plain --preview
python3 -m unittest test_lesson_packs
```

Only run Python you trust. The runner uses a separate process and time limits, but it is not a security sandbox. Opening a JSON file never runs its solution. The optional `connect` command enables live Claude questions and sends the current lesson, draft, recent questions and check result when you ask. Use `--offline` to keep that disabled.

The [add a problem guide](docs/ADD_A_PROBLEM.md) walks through one lesson from JSON to a running check. The [Loop lesson pack skill](skills/loop-lesson-pack/README.md) gives Codex the same process when you ask it to add a problem, with installation and usage instructions for Codex.

See [Contributing](CONTRIBUTING.md) to share your own exercises.
