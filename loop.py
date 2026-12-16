#!/usr/bin/env python3
"""Loop: a small, real terminal tutor. Python 3.9+, no third-party packages."""
from __future__ import annotations
import argparse
import getpass
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import webbrowser
from urllib.parse import quote

from terminal_ui import Screen, safe_text
from terminal_commands import SHORTCUTS
from appearance import THEMES, load_theme, save_theme
from runner import run_checks
from session import Session
from tutor_api import DEFAULT_MODEL, TutorError, ask, make_payload, offline_answer

CLI_DIR = Path(__file__).resolve().parent
ROOT = CLI_DIR.parent.parent if CLI_DIR.parts[-2:] == ('apps', 'cli') else CLI_DIR
LESSONS = ROOT/'shared/content/practice'


def inline_write(session,screen):
    screen.paragraph('Type or paste your full answer. Keep indentation.')
    screen.paragraph('Finish with `.done` on its own line; `.cancel` keeps your existing draft.')
    lines = []
    try:
        while True:
            line = screen.input(screen.style('  | '))
            if line.strip() == '.cancel':
                screen.paragraph('Draft unchanged.')
                return
            if line.strip() == '.done':
                session.write_draft('\n'.join(lines))
                screen.paragraph('✓ Saved. Type `check`, or `next` to continue.')
                return
            lines.append(line)
    except (KeyboardInterrupt,EOFError):
        print()
        screen.paragraph('Writing cancelled. Your previous draft is unchanged.')


def edit(session,screen):
    editor = os.environ.get('VISUAL') or os.environ.get('EDITOR')
    if not editor:
        # nano is an approachable default when available; otherwise use the inline writer.
        editor = shutil.which('nano')
    if not editor or not sys.stdin.isatty():
        inline_write(session,screen)
        return
    screen.paragraph(f'Editing {session.draft_path()}')
    # A VS Code EDITOR should include --wait; we never evaluate a shell command.
    with screen.editor_context():
        process = subprocess.run(shlex.split(editor)+[str(session.draft_path())],check=False)
    if process.returncode:
        screen.paragraph('The editor exited with an error. Your draft file remains available.')
    else:
        screen.paragraph('Back in the lesson. Type `code` to review your draft or `check` to test it.')


def help_text(screen):
    screen.heading('Make it a small loop')
    screen.paragraph('Shortcuts + Enter: `w` write · `r` run · `a` add test · `c` code · `k` check · `h` hint · `d` diagram · `f` full solution · `p` problems · `t` recent · `m` reviewed · `s` export · `e` edit · `o` online · `l` LeetCode · `x` fresh attempt · `q` quit.')
    screen.paragraph('Function keys: Fn + F1 commands · Fn + F2 write · Fn + F5 run · Fn + F6 save · Fn + F7 previous · Fn + F8 next · Fn + F4 lesson/code · Fn + F10 save & back. Ctrl shortcuts also work.')
    screen.paragraph('Appearance: `dark`, `light`, `forest`, `dusk`, or `terminal` (your terminal colors). Your choice is remembered across launches.')
    screen.paragraph('At an empty prompt, ↑/↓ changes sections. Ctrl+T switches lesson/code scroll focus; Page Up/Down scrolls that pane.')
    screen.paragraph('In the full-screen view, `Ctrl+P` opens searchable commands. `Tab` completes a command.')
    groups = [
        ('Move around', [('previous / prev / back', 'Go back; drafts are preserved.'), ('next', 'Move forward.'), ('complete', 'Read the complete reference solution in the final section.'), ('problems / recent', 'Choose a problem or see recent completions.'), ('problem', 'Read the problem and example.'), ('online / leetcode / library', 'Open this problem on Loop, on LeetCode, or browse the library.'), ('lesson', 'Reopen the current explanation.')]),
        ('Practice', [('write', 'Open the split editor; `Ctrl+O` saves, `Ctrl+G` returns. In inline mode, finish with `.done`.'), ('edit', 'Open your draft in your editor.'), ('code', 'Read your current draft.'), ('show / hide', 'Show or hide reference code.'), ('use', 'Replace your draft with the full reference solution.'), ('hint / diagram', 'Get a small hint or visual walkthrough.')]),
        ('Try it', [('check', 'Test the full draft in LeetCode lessons; isolate a helper in the legacy prototype.'), ('run', 'Test your full LeetCode submission.'), ('add-test', 'Add a local JSON input and expected output for this problem.'), ('done', 'Mark reviewed without claiming tests passed.'), ('walkthrough', 'Step through the example diagram.'), ('solution', 'Export your assembled solution.'), ('reset / x', 'Restore starter code; back up the old solution and keep completion history.'), ('undo-reset', 'Recover the code from your last reset.'), ('restart', 'Return to step 1; keep drafts.')]),
        ('Ask anything', [('ask <question>', 'Ask without changing your place.'), ('connect / disconnect', 'Enable Claude or use offline notes.'), ('quit', 'Save and exit.')]),
    ]
    for title, commands in groups:
        screen.heading(title)
        for command, description in commands:
            screen.paragraph(f'`{command}`  {description}')
    print()
    screen.paragraph('You can also just type a question. Offline notes are labeled; live Claude calls send the lesson, your code, recent questions, and the latest test result.', 'muted')


def handle(line,session,screen,connection,model,offline=False):
    value = line.strip()
    command = value.lower().lstrip('/')
    command = SHORTCUTS.get(command,command)
    if not command:
        return True
    modern = session.lesson.get('format') == 'leetcode'
    if command in ('problems','recent'):
        session.save()
        return command
    if command in ('q','quit','exit'):
        session.save()
        screen.paragraph('Saved. Pick up here next time.')
        return False
    if command in THEMES or command=='theme':
        theme = command if command != 'theme' else ('light' if connection.get('theme') == 'dark' else 'dark')
        if connection.get('settings_home'):
            save_theme(connection['settings_home'], theme)
        connection['theme'] = theme
        if hasattr(screen, 'set_theme'): screen.set_theme(theme)
        screen.paragraph(f'{theme.title()} appearance selected. Try `dark`, `light`, `forest`, `dusk` or `terminal`.')
    elif command in ('section-next','section-previous'):
        delta = 1 if command=='section-next' else -1
        session.data['step'] = max(0,min(len(session.lesson['sections']),session.step+delta))
        if modern and session.is_walkthrough: session.data['frame']=0
        session.save()
        screen.lesson(session,connection['key'],model)
    elif command in ('previous','prev','back','next','n'):
        delta = 1 if command in ('next','n') else -1
        if session.move(delta):
            screen.lesson(session,connection['key'],model)
        else:
            screen.paragraph('You are at the first section.' if delta<0 else 'That is the last section. Try run, or restart for another pass.')
    elif command=='complete':
        if modern: session.jump_complete()
        else: session.move(len(session.lesson['sections']))
        screen.lesson(session,connection['key'],model)
    elif not modern and session.is_complete_view and command in ('write','edit','use'):
        screen.paragraph('This is the complete reference for reading. Use `previous` to edit a practice section; your drafts are unchanged.')
    elif modern and command=='done':
        session.mark_completed('reviewed')
        if session.lesson.get('language') == 'notes':
            screen.paragraph('Marked reviewed. You can revisit this answer in Recent completions.')
            return True
        screen.paragraph('Marked reviewed. Saved in Recent completions; passing `run` records a tested completion separately.')
    elif modern and command in ('walkthrough','diagram'):
        session.jump_walkthrough()
        screen.lesson(session,connection['key'],model)
    elif command=='write':
        if hasattr(screen, 'write_code'):
            screen.write_code()
        else:
            inline_write(session,screen)
    elif command in ('online', 'leetcode', 'library'):
        if session.lesson.get('packId') and command != 'library':
            screen.paragraph('This local lesson has no online problem page.')
            return True
        slug = quote(session.lesson['id'], safe='')
        card_id = quote(session.lesson.get('sourceCardId','lc-'+session.lesson['id']), safe='')
        url = ('https://leetcode.com/problems/'+slug+'/' if command == 'leetcode' else
               'https://eli5-leetcode.web.app/leetcode.html' if command == 'library' else
               'https://eli5-leetcode.web.app/problem.html?id='+card_id)
        try:
            opened = webbrowser.open(url, new=2)
        except webbrowser.Error:
            opened = False
        screen.paragraph('Opened the problem in your browser.' if opened else 'Open this link in your browser:')
        screen.paragraph(url)
    elif command=='edit':
        edit(session,screen)
    elif command=='code':
        screen.code(session.full_code() if session.is_complete_view or modern else session.draft_code(),
                    'YOUR COMPLETE CODE' if session.is_complete_view or modern else 'YOUR CODE',language=session.lesson.get('language','python'))
    elif command=='problem':
        screen.paragraph(session.lesson['problem'])
        screen.paragraph('Example: '+session.lesson['example'])
    elif command in ('show','hide','lesson'):
        if command != 'lesson':
            session.data['show_code'] = command=='show'
        session.save()
        screen.lesson(session,connection['key'],model)
    elif command=='use':
        session.write_draft(session.lesson['reference'] if modern else session.section['reference'])
        if session.lesson.get('language') == 'notes':
            screen.paragraph('Reference copied to your notes. Type done to record a review.')
            return True
        screen.paragraph('Full reference copied into your solution. Type `run` to test it.' if modern else 'Reference copied into your draft. Type `check` to run it, or `edit` to change it.')
    elif command in ('hint','diagram'):
        if command == 'diagram':
            screen.diagram(session.section['diagram'])
        else:
            screen.heading('A small hint')
            last = session.last_check() or {}
            applicable = last.get('scope') == 'complete solution' or last.get('section') == session.step+1
            screen.paragraph(last.get('hint', session.section['hint']) if applicable else session.section['hint'])
    elif command in ('check','run'):
        if session.lesson.get('language')=='notes':
            screen.paragraph('Compare your notes with the reference using Fn + F9 while writing. Type done to record a review.')
            return True
        complete = modern or command=='run' or session.is_complete_view
        screen.paragraph('Checking your full solution…' if complete else 'Checking this section; earlier helpers use the reference implementation…')
        result = run_checks(session.check_lesson() if modern else session.lesson,session.drafts(),min(session.step,len(session.lesson['sections'])-1),complete=complete)
        session.record_check(result,complete)
        screen.check_result(result)
        if result['passed'] and complete:
            screen.paragraph('Passed local tests and saved to Recent completions. `solution` exports your code; `problems` chooses another problem.' if modern else 'Your complete solution passed. Type `solution` to export it, or `restart` to repeat.')
        elif not result['passed']:
            screen.paragraph('Type `hint`, `edit`, or ask a question about the failure.')
    elif command=='add-test':
        if not modern or session.lesson.get('language','python')!='python':
            screen.paragraph('Custom tests are available for Python problems.')
            return True
        screen.paragraph('Enter JSON arguments in method order, for example [[1,2,3]]. Empty input cancels.')
        raw=screen.input('Args JSON › ')
        if not raw.strip(): return True
        args=json.loads(raw)
        if not isinstance(args,list): raise ValueError('Arguments must be a JSON array.')
        screen.paragraph('Enter the expected return value as JSON.')
        raw=screen.input('Expected JSON › ')
        if not raw.strip(): return True
        expected=json.loads(raw)
        count=session.add_custom_test(args,expected)
        screen.paragraph(f'Saved your test {count}. Type r and press Enter to run it with the other cases.')
    elif command=='solution':
        target = session.export()
        screen.paragraph(f'Exported your drafts (not reference code):\n{target}')
        if session.lesson.get('language') != 'notes':
            screen.paragraph('Use run to verify the complete solution before submitting it.')
    elif command in ('reset', 'undo-reset'):
        if not modern:
            screen.paragraph('Fresh attempts are available in the LeetCode problem library.')
            return True
        if command == 'reset':
            session.reset_draft()
        else:
            session.undo_reset()
        screen.lesson(session,connection['key'],model)
        screen.paragraph('Starter restored. Previous code backed up; `undo-reset` recovers it. Completion history kept.' if command == 'reset' else 'Previous code restored. Use `write` to continue.')
    elif command=='restart':
        session.data['step']=0
        session.save()
        screen.lesson(session,connection['key'],model)
        screen.paragraph('Started another pass. Your drafts are still here; use write to replace a section.')
    elif command in ('help','?','commands'):
        if command=='help' and value=='?' and hasattr(screen,'terminal'):
            screen.terminal.shortcut_help()
        else:
            help_text(screen)
    elif command=='disconnect':
        connection['key']=''
        screen.paragraph('Using offline notes for this session.')
    elif command=='connect':
        if offline:
            screen.paragraph('This session was started with --offline. Restart without it to enable Claude.')
        elif not sys.stdin.isatty():
            screen.paragraph('Connect from an interactive terminal, or set ANTHROPIC_API_KEY before launching.')
        else:
            screen.paragraph('Enter an Anthropic API key privately. It stays in memory for this session.')
            key = (screen.secret('API key (hidden; Enter to cancel): ') if hasattr(screen,'secret') else getpass.getpass('  API key (hidden; Enter to cancel): ')).strip()
            if key:
                connection['key']=key
                screen.paragraph('Key loaded; your next question will contact Claude. The key is never saved with your drafts.')
    else:
        question = value[4:].strip() if value.lower().startswith('ask ') else value
        if not question:
            return True
        if len(question)>4000:
            screen.paragraph('Please keep each question under 4,000 characters.')
            return True
        if connection['key']:
            screen.paragraph('Claude is thinking…')
            payload = make_payload(session.lesson,session.step,session.drafts(),session.data['history'],question,session.last_check(),model)
            try:
                answer = ask(connection['key'],payload)
            except TutorError as error:
                screen.paragraph(str(error))
                return True
            screen.heading('Claude')
        else:
            answer = offline_answer(question,session.section,session.lesson if modern else None)
            screen.heading('Offline note')
        print()
        screen.answer(answer)
        session.data['history'].append({'section':session.step+1,'question':question,'answer':answer,'source':'claude' if connection['key'] else 'offline'})
        session.save()
        print()
        screen.paragraph(f'Still on section {session.step+1}. Continue whenever you are ready.', 'muted')
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('problem',nargs='?',help='Problem slug; omit to choose from the library')
    parser.add_argument('--pack', type=Path, help='Use a standalone JSON lesson pack')
    parser.add_argument('--packs-dir', type=Path, help='Folder for the Load JSON menu')
    parser.add_argument('--validate-pack', type=Path, help='Check a pack without running code or saving progress')
    parser.add_argument('--legacy',action='store_true',help='Open the original four-helper Rotting Oranges prototype')
    parser.add_argument('--state-dir',default=os.environ.get('LOOP_TUTOR_HOME',str(Path.home()/'.loop-tutor')))
    parser.add_argument('--model',default=os.environ.get('LOOP_CLAUDE_MODEL',DEFAULT_MODEL))
    parser.add_argument('--theme',choices=THEMES,help='Choose app colors; theme commands remember your preference')
    parser.add_argument('--plain',action='store_true',help='No colors or screen clearing')
    parser.add_argument('--offline',action='store_true',help='Never call the API')
    parser.add_argument('--preview',action='store_true',help='Preview without writing progress')
    parser.add_argument('--inline',action='store_true',help='Use a scrolling transcript')
    args = parser.parse_args(argv)
    screen=Screen(args.plain)
    connection={'key':'' if args.offline else os.environ.get('ANTHROPIC_API_KEY',''),
                'theme':args.theme or load_theme(args.state_dir), 'settings_home':args.state_dir}
    from catalog import load_catalog
    from practice_session import PracticeSession, progress
    from problem_picker import choose, print_picker
    fullscreen=screen.tty and not args.plain and not args.inline and os.environ.get('TERM') not in ('dumb',None)
    try:
        from lesson_packs import PACKS, DEMO, load_pack
        if args.validate_pack:
            validated = load_pack(args.validate_pack)
            count = sum(len(l['tests']) for l in validated if l['language'] != 'notes')
            print(f"Valid pack — {len(validated)} lesson(s), {count} automated tests")
            return 0
        builtin = load_catalog(ROOT) if (LESSONS/'catalog.json').is_file() and (ROOT/'shared/content/coding/cards.json').is_file() else None
        lessons = load_pack(args.pack) if args.pack else builtin or load_pack(DEMO)
        connection.update(builtin=builtin, active_lessons=lessons,
                          pack_folder=(args.packs_dir or PACKS).expanduser())
        by_id={l['id']:l for l in lessons}
        selected=args.problem
        if args.legacy:
            if not (LESSONS/'rotting-oranges.json').is_file(): raise ValueError('The legacy prototype is only in the full Loop checkout.')
            if selected not in (None,'rotting-oranges'): raise ValueError('Legacy mode supports only rotting-oranges.')
            selected='rotting-oranges'
        if selected and selected not in by_id: raise ValueError('Unknown problem. Omit the problem name to open the picker.')
        def open_session(id,home,legacy=False):
            if legacy: return Session(home,json.loads((LESSONS/'rotting-oranges.json').read_text()))
            return PracticeSession(home,by_id[id])
        if args.preview:
            import tempfile
            with tempfile.TemporaryDirectory(prefix='loop-preview-') as home:
                if selected: screen.lesson(open_session(selected,home,args.legacy),connection['key'],args.model)
                else: print_picker(screen,*progress(home,lessons))
            return 0
        session=None; recent=False; legacy=args.legacy
        while True:
            if selected is None:
                selected=choose(args.state_dir,lessons,screen,fullscreen,
                                session.lesson['id'] if session else None,recent,connection)
                if connection.pop('library_changed', False):
                    lessons = connection['active_lessons']
                    by_id = {l['id']:l for l in lessons}
                    session = None
                if selected is None:
                    if session:
                        selected=session.lesson['id']
                    else: return 0
            session=open_session(selected,args.state_dir,legacy)
            if fullscreen:
                from terminal_app import run
                result=run(session,connection,args.model,args.offline,handle,screen.color)
            else:
                screen.lesson(session,connection['key'],args.model)
                while True:
                    try:
                        result=handle(input('\n  '+screen.style('› ','green')),session,screen,connection,args.model,args.offline)
                        if result in ('problems','recent') or not result: break
                    except (OSError,ValueError) as error:
                        screen.paragraph(f'Could not complete that action: {error}')
            if result in ('problems','recent'):
                session.save(); selected=None; recent=result=='recent'; legacy=False
                continue
            return 0
    except (KeyboardInterrupt,EOFError):
        screen.paragraph('Saved. See you next time.')
        return 0
    except (OSError,ValueError) as error:
        screen.paragraph(str(error))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
