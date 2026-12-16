"""Small multiline Python editor with a lesson alongside the learner's draft."""
import contextlib
import io
import curses
import sys
import textwrap
import hashlib
import json
from editor_tools import PAIRS, brackets, compare, toggle_comment, type_char
from session import atomic_write

from runner import run_checks
from terminal_ui import Screen, python_styles, safe_text
from terminal_app import cells, FixedScreen, left_click


class Buffer:
    def __init__(self, text):
        self.lines = text.expandtabs(4).rstrip('\n').split('\n')
        self.row = self.col = 0
        self.undo_stack = []
        self.saved = self.text

    @property
    def text(self):
        return '\n'.join(self.lines)+'\n'

    @property
    def dirty(self):
        return self.text != self.saved

    def checkpoint(self):
        self.undo_stack.append((self.lines[:], self.row, self.col))
        self.undo_stack = self.undo_stack[-100:]

    def insert(self, text, indent=False):
        text = text.replace('\r\n', '\n').replace('\r', '\n').expandtabs(4)
        if len((self.text+text).encode()) > 64000:
            raise ValueError('Draft limit is 64 KB; this insertion was not applied.')
        self.checkpoint()
        line = self.lines[self.row]
        if indent and text == '\n':
            prefix = line[:self.col]
            amount = len(prefix)-len(prefix.lstrip(' '))
            if prefix.rstrip().endswith(':'):
                amount += 4
            text += ' '*amount
        parts = text.split('\n')
        replacement = [line[:self.col]+parts[0]]+parts[1:]
        replacement[-1] += line[self.col:]
        old_col = self.col
        self.lines[self.row:self.row+1] = replacement
        self.row += len(parts)-1
        self.col = old_col+len(parts[0]) if len(parts) == 1 else len(parts[-1])

    def backspace(self):
        if not (self.row or self.col):
            return
        self.checkpoint()
        if self.col:
            line = self.lines[self.row]
            if PAIRS.get(line[self.col-1]) == line[self.col:self.col+1]:
                self.lines[self.row] = line[:self.col-1]+line[self.col+1:]
                self.col -= 1
                return
            count = min(self.col, self.col % 4 or 4) if not line[:self.col].strip() else 1
            self.lines[self.row] = line[:self.col-count]+line[self.col:]
            self.col -= count
        else:
            self.col = len(self.lines[self.row-1])
            self.lines[self.row-1] += self.lines.pop(self.row)
            self.row -= 1

    def delete(self):
        line = self.lines[self.row]
        if self.col < len(line):
            self.checkpoint()
            self.lines[self.row] = line[:self.col]+line[self.col+1:]
        elif self.row+1 < len(self.lines):
            self.checkpoint()
            self.lines[self.row] += self.lines.pop(self.row+1)

    def dedent(self):
        line = self.lines[self.row]
        count = min(4, len(line)-len(line.lstrip(' ')))
        if count:
            self.checkpoint()
            self.lines[self.row] = line[count:]
            self.col = max(0, self.col-count)

    def move(self, row=0, col=0):
        if col < 0 and self.col == 0 and self.row:
            self.row -= 1
            self.col = len(self.lines[self.row])
        elif col > 0 and self.col == len(self.lines[self.row]) and self.row+1 < len(self.lines):
            self.row += 1
            self.col = 0
        else:
            self.row = max(0, min(len(self.lines)-1, self.row+row))
            self.col = max(0, min(len(self.lines[self.row]), self.col+col))

    def undo(self):
        if self.undo_stack:
            self.lines, self.row, self.col = self.undo_stack.pop()

    def cut_line(self):
        self.checkpoint()
        self.lines.pop(self.row)
        if not self.lines:
            self.lines = ['']
        self.row = min(self.row, len(self.lines)-1)
        self.col = min(self.col, len(self.lines[self.row]))


class Editor:
    def __init__(self, terminal):
        self.terminal, self.session, self.window = terminal, terminal.session, terminal.window
        self.original = self.session.draft_code()
        self.buffer = Buffer(self.original)
        if self.session.lesson.get('language')=='sql' and self.original==self.session.lesson['starter']:
            self.buffer.col = len(self.buffer.lines[0])
        elif self.session.lesson.get('language','python')=='python' and self.session.lesson.get('format') == 'leetcode' and self.original == self.session.lesson['starter']:
            self.buffer.lines.append('        ')
            self.buffer.row = len(self.buffer.lines)-1
            self.buffer.col = 8
            self.buffer.saved = self.buffer.text
        self.top = self.left = 0
        self.focus_notes = False
        self.status = 'Click a step or use Fn + F7 / Fn + F8. Esc opens save options.'
        self._source, self._styles = None, []
        self.sql = self.session.lesson.get('language') == 'sql'
        self.recovery = self.session.draft_path().with_suffix('.autosave.json')
        self.snapshot = None
        self.autosave_blocked = False
        self.recover()
        if not terminal.text:
            with contextlib.redirect_stdout(terminal):
                FixedScreen(terminal).lesson(self.session, terminal.connection['key'], '')

    def fingerprint(self):
        return hashlib.sha256(self.original.encode()).hexdigest()

    def recover(self):
        if not self.recovery.exists():
            return
        try:
            payload = self.recovery.read_text()
            data = json.loads(payload)
            if data['base'] != self.fingerprint():
                raise ValueError
            text = data['text']
            if not isinstance(text,str) or len(text.encode()) > 64000:
                raise ValueError
            row, col = int(data['row']), int(data['col'])
            self.buffer.checkpoint()
            self.buffer.lines = text.removesuffix('\n').split('\n')
            self.buffer.row = max(0,min(row,len(self.buffer.lines)-1))
            self.buffer.col = max(0,min(col,len(self.buffer.lines[self.buffer.row])))
            self.snapshot = payload
            self.status = 'Recovered autosave · Fn + F6 save · Esc then D discard'
        except (OSError,KeyError,ValueError,TypeError):
            self.autosave_blocked = True
            self.status = 'Separate recovery file kept. Autosave paused to protect it.'

    def sync_recovery(self, clear=False):
        if self.autosave_blocked:
            return
        current = self.recovery.read_text() if self.recovery.exists() else None
        if current != self.snapshot:
            self.autosave_blocked = True
            self.status = 'Recovery changed in another editor. Autosave paused.'
            return
        if clear or not self.buffer.dirty:
            if current is not None:
                self.recovery.unlink(missing_ok=True)
                self.snapshot = None
            return
        if self.session.draft_path().read_text() != self.original:
            self.status = 'Draft changed elsewhere. Autosave paused.'
            return
        payload = json.dumps(dict(base=self.fingerprint(),text=self.buffer.text,
                                  row=self.buffer.row,col=self.buffer.col))
        if payload != self.snapshot:
            atomic_write(self.recovery,payload)
            self.snapshot = payload
            self.status = 'Autosaved recovery copy · Fn + F6 save · Esc for options'

    def save(self):
        if not self.buffer.dirty:
            self.sync_recovery(clear=True)
            self.status = '✓ Draft is already saved.'
            return
        if self.session.draft_path().read_text() != self.original:
            raise ValueError('Draft changed in another editor. Your buffer is still here; save was stopped.')
        self.session.write_draft(self.buffer.text)
        self.original = self.session.draft_path().read_text()
        self.buffer.saved = self.buffer.text
        self.status = '✓ Draft saved.'
        self.sync_recovery(clear=True)
        self.terminal.refresh_state()

    def check(self):
        self.save()
        if self.session.lesson.get('language')=='notes':
            compare(self.terminal,self.buffer.text,self.session.lesson['reference'])
            self.status = 'Notes saved. Type done at the lesson prompt to record a review.'
            return
        self.status = 'Checking your query…' if self.sql else 'Checking your full Solution class…' if self.session.lesson.get('format') == 'leetcode' else 'Checking this section with reference helpers…'
        self.draw()
        complete = self.session.lesson.get('format') == 'leetcode'
        result = run_checks(self.session.check_lesson() if complete else self.session.lesson, self.session.drafts(), self.session.step, complete=complete)
        self.session.record_check(result, complete)
        self.terminal.refresh_state()
        self.status = ('✓ ' if result['passed'] else '↳ ')+result['message']
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            Screen.check_result(FixedScreen(self.terminal), result)
        self.terminal.text += '\n'+output.getvalue()
        self.terminal.scroll = 0
        if result.get('failure', {}).get('line'):
            self.buffer.row = min(len(self.buffer.lines)-1, max(0, result['failure']['line']-1))
            self.buffer.col = min(self.buffer.col, len(self.buffer.lines[self.buffer.row]))
        if self.terminal.pane_layout()[2] is None:
            self.focus_notes = True

    def move_lesson(self, delta=0, target=None):
        if self.session.lesson.get('format') != 'leetcode':
            self.status = 'Legacy sections use separate drafts. Ctrl+G saves and returns before changing sections.'
            return
        if target is not None:
            if target == self.session.step:
                return
            self.session.data.update(step=target, frame=0)
            self.session.save()
        elif not self.session.move(delta):
            self.status = 'Already at the first section.' if delta < 0 else 'Already at the complete solution.'
            return
        # Re-render only the guidance. Keep the same live buffer, undo history,
        # cursor, focus, and code viewport; navigating never writes the draft.
        t = self.terminal
        was_suspended = t.suspended
        t.suspended = True
        try:
            with contextlib.redirect_stdout(t):
                FixedScreen(t).lesson(self.session, t.connection['key'], '')
        finally:
            t.suspended = was_suspended
        where = self.session.section['title']
        if self.session.is_walkthrough:
            where += f" · frame {self.session.data['frame']+1}/{len(self.session.lesson['walkthrough'])}"
        self.status = where + (' · unsaved edits kept' if self.buffer.dirty else ' · draft saved')

    def draw(self):
        t, w, b = self.terminal, self.window, self.buffer
        height, width = w.getmaxyx()
        t.focus_code = not self.focus_notes
        t.draw(present=False)
        if height < 12 or width < 40:
            w.refresh()
            return
        left, lesson_width, code_left = t.pane_layout()
        top, bottom = t.pane_bounds()
        controls = t.editor_shortcuts()
        for y in range(1, top-1):
            t.put(y, 1, ' '*(width-2))
        t.actions.clear()
        t.shortcuts(controls, limit=top-2)
        cursor = (top+1, left+2)
        capacity = max(1, bottom-top-1)
        # Keep the exact main-screen geometry and lesson scroll position.
        # Only the existing code pane becomes editable.
        if code_left is not None or not self.focus_notes:
            x = code_left if code_left is not None else left
            ew = width-x-1 if code_left is not None else lesson_width
            for y in range(top, bottom+1):
                t.put(y, x, ' '*ew)
            heading = 'YOUR NOTES' if self.session.lesson.get('language') == 'notes' else 'YOUR CODE'
            title = heading+' · '+('UNSAVED' if b.dirty else 'EDITING')
            t.box(top, x, bottom-top+1, ew, title, active=not self.focus_notes)
            if b.dirty:
                t.put(top, x+2, ' '+title+' ', t.attr('1;33') | curses.A_REVERSE)
            digits = max(2, len(str(len(b.lines))))
            gutter = digits+3
            code_width = max(1, ew-gutter-3)
            self.top = min(self.top, b.row)
            self.top = max(self.top, b.row-capacity+1)
            # Keep a small horizontal margin; never wrap or truncate the draft itself.
            self.left = min(self.left, b.col)
            while sum(cells(c) for c in b.lines[b.row][self.left:b.col]) >= code_width:
                self.left += 1
            if self._source != b.text:
                self._source = b.text
                notes = self.session.lesson.get('language') == 'notes'
                self._styles = [[None]*len(line) for line in b.lines] if notes else python_styles(b.text)
                self._matches = {} if notes else brackets(b.text)
            active = (b.row, b.col)
            if active not in self._matches:
                active = (b.row,b.col-1)
            pair = {active,self._matches[active]} if active in self._matches else set()
            for row in range(self.top, min(len(b.lines), self.top+capacity)):
                y = top+1+row-self.top
                if row == b.row:
                    t.put(y,x+1,'›',t.attr('1;36'))
                    t.put(y,x+2,' '*(ew-3),t.attr('line'))
                failure = (t.latest or {}).get('failure', {}) if not b.dirty else {}
                failed_line = failure.get('line') == row+1
                t.put(y, x+2, str(row+1).rjust(digits)+(' !' if failed_line else ' │'),
                      t.attr('1;31') if failed_line else (t.attr('1;36') | curses.A_REVERSE) if row == b.row else curses.A_DIM)
                visible = b.lines[row][self.left:self.left+code_width]
                col = x+2+gutter
                used = 0
                for offset, char in enumerate(visible):
                    kind = self._styles[row][self.left+offset]
                    attr = t.attr(Screen.COLORS[kind]) if kind else 0
                    if (row,self.left+offset) in pair:
                        attr = t.attr('1;33') | curses.A_REVERSE
                    elif row == b.row:
                        attr = t.attr('line') | curses.A_BOLD if 'line' in t.colors else attr | curses.A_BOLD
                    # Control characters never reach curses; text stays intact on disk.
                    display = char if char.isprintable() else '·'
                    if used+cells(display) > code_width:
                        break
                    t.put(y, col+used, display, attr)
                    used += cells(display)
            if not self.focus_notes:
                cursor_width = sum(cells(c) for c in b.lines[b.row][self.left:b.col])
                cursor = (top+1+b.row-self.top, min(width-3, x+2+gutter+cursor_width))
        for y in range(bottom+1, height):
            t.put(y, 1, ' '*(width-2))
        status_lines = textwrap.wrap(safe_text(self.status), width-4)[:1]
        for offset, line in enumerate(status_lines):
            t.put(bottom+1+offset, 2, line, t.attr('32') if self.status.startswith('✓') else 0)
        if self.status.startswith('Unsaved changes'):
            t.shortcuts([('S', 'Save'), ('D', 'Discard'), ('Esc', 'Keep editing')], y=height-2, limit=1)
        else:
            actions = [('Fn + F9', 'Compare'), ('Fn + F3', 'Comment'), ('Fn + F4', 'Lesson/code'), ('Esc', 'Exit options')]
            if self.session.lesson.get('language') == 'notes':
                actions = [('Fn + F4', 'Lesson/notes'), ('Esc', 'Exit options')]
            t.shortcuts(actions, y=height-2, limit=1)
        t.put(height-1, 2, 'Tab indent · Shift+Tab dedent · Ctrl+U undo · Ctrl+K cut line · PgUp/PgDn '+('lesson' if self.focus_notes else 'code') if width >= 85 else 'Fn + F4 lesson · Fn + F10 save & back', curses.A_DIM)
        w.move(*cursor)
        w.refresh()

    def exit_choice(self, key=None):
        if not self.buffer.dirty:
            self.sync_recovery(clear=True)
            return True
        self.status = 'Unsaved changes: S save & leave · D discard · any other key continues editing.'
        self.draw()
        try:
            if key is None:
                key = self.window.get_wch()
            if key == curses.KEY_MOUSE:
                point = left_click()
                if point and point[1] == self.window.getmaxyx()[0]-2:
                    key = self.terminal.actions.get(point)
        except KeyboardInterrupt:
            return False
        if isinstance(key, str) and key.lower() == 's':
            self.save()
            return True
        self.status = 'Editing continued.'
        if isinstance(key, str) and key.lower() == 'd':
            self.sync_recovery(clear=True)
            return True
        return False

    def escape(self):
        # Bracketed paste arrives as ESC [200~ ... ESC [201~. Preserve its
        # indentation exactly; only a manually typed Enter auto-indents.
        suffix = ''
        self.window.timeout(5)
        try:
            for _ in range(5):
                try:
                    key = self.window.get_wch()
                except curses.error:
                    break
                if not suffix and key != '[':
                    # A fast Esc followed by S must not eat the save keystroke.
                    return self.exit_choice(key)
                if not isinstance(key, str):
                    break
                suffix += key
                if key == '~':
                    break
        finally:
            self.window.timeout(-1)
        if suffix == '[200~':
            text = ''
            while not text.endswith('\x1b[201~'):
                key = self.window.get_wch()
                if isinstance(key, str):
                    text += key
                if len(text) > 65000:
                    # Drain the remainder before returning to command handling.
                    tail = text[-6:]
                    while not tail.endswith('\x1b[201~'):
                        key = self.window.get_wch()
                        if isinstance(key, str): tail = (tail+key)[-6:]
                    raise ValueError('Paste exceeds the 64 KB limit; nothing was inserted.')
            self.buffer.insert(text[:-6])
            return False
        return self.exit_choice() if not suffix else False

    def run(self):
        stream = sys.__stdout__
        stream.write('\033[?2004h')
        stream.flush()
        try:
            while True:
                self.draw()
                try:
                    # Only wake for pending changes, then go back to blocking input.
                    b = self.buffer
                    if not self.autosave_blocked and (b.dirty or self.snapshot is not None):
                        self.window.timeout(900)
                        try:
                            key = self.window.get_wch()
                        except curses.error:
                            self.window.timeout(-1)
                            self.sync_recovery()
                            self.draw()
                            key = self.window.get_wch()
                        finally:
                            self.window.timeout(-1)
                    else:
                        key = self.window.get_wch()
                    if key == curses.KEY_MOUSE:
                        point = left_click()
                        if not point:
                            continue
                        target = self.terminal.section_at(*point)
                        if target is not None:
                            self.move_lesson(target=target)
                            continue
                        key = {'Fn + F3':curses.KEY_F3, 'Fn + F9':curses.KEY_F9, 'Fn + F5':curses.KEY_F5, 'Fn + F6':curses.KEY_F6,
                               'Fn + F7':curses.KEY_F7, 'Fn + F8':curses.KEY_F8,
                               'Fn + F10':curses.KEY_F10, 'Fn + F4':curses.KEY_F4, 'Esc':'\x1b'}.get(self.terminal.actions.get(point))
                        if key is None:
                            continue
                    if key in ('\x07', curses.KEY_F10):
                        self.save()
                        return
                    if key in ('\x0f', curses.KEY_F6):
                        self.save()
                    elif key == curses.KEY_F3 and self.session.lesson.get('language') != 'notes':
                        toggle_comment(b,self.sql)
                    elif key == curses.KEY_F9:
                        compare(self.terminal,b.text,self.session.lesson.get('reference',self.session.section['reference']))
                    elif key in ('\x0e', '\x10', curses.KEY_F7, curses.KEY_F8):
                        self.move_lesson(1 if key in ('\x0e', curses.KEY_F8) else -1)
                    elif key in ('\x12', curses.KEY_F5):
                        self.check()
                    elif key in ('\x14', curses.KEY_F4):
                        self.focus_notes = not self.focus_notes
                    elif key in ('\x03', '\x04'):
                        if self.exit_choice(): return
                    elif key == '\x1b':
                        if self.escape(): return
                    elif key == curses.KEY_RESIZE:
                        continue
                    elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                        amount = max(1, self.window.getmaxyx()[0]-10)
                        if self.focus_notes:
                            self.terminal.scroll = max(0, self.terminal.scroll+(amount if key == curses.KEY_PPAGE else -amount))
                        else:
                            b.move(row=-amount if key == curses.KEY_PPAGE else amount)
                    elif self.focus_notes:
                        if key == curses.KEY_UP: self.terminal.scroll += 1
                        elif key == curses.KEY_DOWN: self.terminal.scroll = max(0, self.terminal.scroll-1)
                    elif key == '\x15':
                        b.undo()
                    elif key == '\x0b':
                        b.cut_line()
                    elif key in ('\n', '\r', curses.KEY_ENTER):
                        b.insert('\n', indent=True)
                    elif key == '\t':
                        b.insert(' '*(4-b.col % 4))
                    elif key == curses.KEY_BTAB:
                        b.dedent()
                    elif key in ('\x7f', '\b', curses.KEY_BACKSPACE):
                        b.backspace()
                    elif key == curses.KEY_DC:
                        b.delete()
                    elif key == curses.KEY_UP: b.move(row=-1)
                    elif key == curses.KEY_DOWN: b.move(row=1)
                    elif key == curses.KEY_LEFT: b.move(col=-1)
                    elif key == curses.KEY_RIGHT: b.move(col=1)
                    elif key in (curses.KEY_HOME, '\x01'): b.col = 0
                    elif key in (curses.KEY_END, '\x05'): b.col = len(b.lines[b.row])
                    elif isinstance(key, str) and key.isprintable():
                        if self.session.lesson.get('language')=='notes': b.insert(key)
                        else: type_char(b,key)
                except KeyboardInterrupt:
                    try:
                        if self.exit_choice(): return
                    except (ValueError, OSError) as error:
                        self.status = str(error)
                except (ValueError, OSError) as error:
                    self.status = str(error)
        finally:
            stream.write('\033[?2004l')
            stream.flush()
            self.terminal.draw()


def write_code(terminal):
    Editor(terminal).run()
