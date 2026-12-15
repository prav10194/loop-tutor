# Loop lesson pack skill

`loop-lesson-pack` helps Codex add a problem to an existing Loop Tutor JSON pack or create a new pack from your notes. It guides the solution, teaching sections, test cases, optional ASCII walkthrough, validation, and a final check in the app. The instructions Codex reads are in [SKILL.md](SKILL.md).

## Install in Codex

Clone [Loop Tutor](https://github.com/prav10194/loop-tutor), then run these commands from the cloned repository.

```sh
mkdir -p "$HOME/.codex/skills/loop-lesson-pack"
cp skills/loop-lesson-pack/SKILL.md "$HOME/.codex/skills/loop-lesson-pack/SKILL.md"
```

Start a new Codex chat after installation so the skill appears in the available skills list. The skill works with a Loop Tutor checkout or installed app. It produces JSON for the app's **Load JSON** menu.

## Use it

Ask Codex in plain language or name the skill directly.

> Use `$loop-lesson-pack` to add Number of Islands to my graph pack. Start from the solution I already wrote, keep the LeetCode method signature, add a small grid walkthrough, and run the cases.

You can also ask it to turn your notes into a new pack or update an existing lesson. Provide a LeetCode link or your solution if you want a particular version. If the solution already exists in your connected Loop curriculum, the skill tells Codex to look there first.

For the JSON fields and manual workflow, see [Add a problem](../../docs/ADD_A_PROBLEM.md). For the app controls and pack selection, see the [main README](../../README.md).

The built-in 150-problem library follows the main Loop curriculum release process. Ask for a built-in content update or web and iOS sync explicitly when that is what you want.
