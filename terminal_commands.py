"""Discoverable actions for the terminal's searchable command palette."""

import re

# Shortcuts are submitted with Enter, so ordinary questions remain editable.
SHORTCUTS = {
    'w':'write', 'r':'run', 'c':'code', 'k':'check', 'h':'hint',
    'd':'diagram', 'o':'online', 'l':'leetcode', 'f':'complete', 's':'solution',
    'p':'problems', 'b':'problems', 't':'recent', 'm':'done', 'e':'edit',
    'n':'next', 'a':'add-test', 'x':'reset', 'q':'quit', '?':'help',
}


def shortcut_label(command):
    key = next((key for key,value in SHORTCUTS.items() if value == command), '')
    return f'{key} · {command}' if key else command


COMMANDS = [
    ('theme', 'Toggle dark / light', 'Switch app appearance and remember it next time'),
    ('dark', 'Dark appearance', 'Charcoal background with soft syntax colors'),
    ('forest', 'Forest appearance', 'Emerald background and mint controls'),
    ('dusk', 'Dusk appearance', 'Indigo background and lilac controls'),
    ('light', 'Light appearance', 'Light background with readable syntax colors'),
    ('terminal', 'Use terminal appearance', 'Follow your existing terminal colors'),
    ('problems', 'Choose a problem', 'Return to your problem library and saved lessons'),
    ('recent', 'Recent completions', 'See reviewed problems and locally tested solutions'),
    ('done', 'Mark reviewed', 'Save a review completion without claiming tests passed'),
    ('walkthrough', 'Example walkthrough', 'Follow the example one diagram frame at a time'),
    ('previous', 'Previous section', 'Go back without losing your draft'),
    ('next', 'Next section', 'Continue to the next small step'),
    ('complete', 'Read the complete solution', 'Jump to the final section with all reference code together'),
    ('write', 'Write beside the lesson', 'Edit in the code pane; Ctrl+O saves, Ctrl+G returns'),
    ('edit', 'Open your editor', 'Edit the saved Python draft'),
    ('code', 'Read your code', 'Show your current draft with syntax colors'),
    ('check', 'Check this section', 'Test your full draft in LeetCode lessons'),
    ('run', 'Run the full solution', 'Test your complete LeetCode solution'),
    ('add-test', 'Add your test case', 'Save JSON inputs and an expected return for this problem'),
    ('hint', 'Get a hint', 'A small nudge for the current step or error'),
    ('diagram', 'See the diagram', 'Walk through an ASCII example'),
    ('show', 'Show the reference', 'Read the solution for this section'),
    ('hide', 'Hide the reference', 'Practice recalling the code from memory'),
    ('problem', 'Read the problem', 'Review the question and example'),
    ('online', 'View problem on Loop', 'Open the public problem page on our website'),
    ('leetcode', 'View problem on LeetCode', 'Open the original LeetCode question'),
    ('library', 'Browse online problems', 'Open the full Loop problem library'),
    ('lesson', 'Back to the lesson', 'Reopen the explanation without changing steps'),
    ('use', 'Copy reference into draft', 'Replaces your draft with the full reference in LeetCode lessons'),
    ('solution', 'Export your solution', 'Save your assembled code as solution.py'),
    ('reset', 'Clear code and start again', 'Restore the starter; back up your solution and keep completion history'),
    ('undo-reset', 'Recover code from last reset', 'Restore the solution backed up before starting again'),
    ('restart', 'Start another pass', 'Return to section one; keep your drafts'),
    ('connect', 'Connect Claude', 'Enter an API key privately for live questions'),
    ('disconnect', 'Use offline notes', 'Stop using the API for this session'),
    ('help', 'Read all help', 'Browse the command guide'),
    ('quit', 'Save and quit', 'Keep your place for next time'),
]


def matching_commands(query):
    """Rank exact command names first, then search names and descriptions."""
    query = query.strip().lower()
    query = SHORTCUTS.get(query,query)
    matches = [item for item in COMMANDS if all(word in ' '.join(item).lower() for word in query.split())]
    return sorted(matches, key=lambda item: (item[0] != query, not item[0].startswith(query),
        not all(re.search(r'\b'+re.escape(word)+r'\b', ' '.join(item).lower()) for word in query.split())))
