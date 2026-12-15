"""Typing helpers and a read-only comparison of the live buffer."""
import curses
import difflib
import io
import tokenize
from itertools import zip_longest
from terminal_ui import safe_text
from terminal_app import visual_lines

PAIRS = {'(':')', '[':']', '{':'}', '"':'"', "'":"'"}


def brackets(source):
    stack, matches = [], {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type != tokenize.OP:
                continue
            value = token.string
            pos = token.start[0]-1, token.start[1]
            if value in '([{':
                stack.append((value, pos))
            elif value in ')]}' and stack:
                opening, start = stack.pop()
                if PAIRS[opening] == value:
                    matches[start] = pos
                    matches[pos] = start
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return matches


def type_char(buffer, char):
    line, col = buffer.lines[buffer.row], buffer.col
    after = line[col:col+1]
    before = line[:col]
    if after == char and char in PAIRS.values() and not before.endswith('\\'):
        buffer.col += 1
        return
    pair = char in PAIRS and (not after or after.isspace() or after in ')]},:;')
    if pair and char in ('"', "'"):
        pair = not before.endswith('\\') and before.count(char) % 2 == 0
    if pair and '#' not in before:
        buffer.insert(char+PAIRS[char])
        buffer.col -= 1
    else:
        buffer.insert(char)


def toggle_comment(buffer, sql=False):
    line = buffer.lines[buffer.row]
    offset = len(line)-len(line.lstrip())
    prefix = '--' if sql else '#'
    remove = line[offset:].startswith(prefix)
    n = len(prefix)+int(line[offset+len(prefix):].startswith(' ')) if remove else 0
    insert = '' if remove else prefix+' '
    buffer.checkpoint()
    buffer.lines[buffer.row] = line[:offset]+insert+line[offset+n:]
    if buffer.col >= offset:
        buffer.col = max(offset, buffer.col+len(insert)-n)


def comparison_rows(draft, reference, width):
    left, right = draft.splitlines(), reference.splitlines()
    # Align unchanged blocks, padding the shorter column when a line wraps.
    for tag, a, b, c, d in difflib.SequenceMatcher(None, left, right).get_opcodes():
        for i,j in zip_longest(range(a,b),range(c,d)):
            def wrap(lines, index):
                if index is None:
                    return []
                parts = visual_lines(safe_text(lines[index]).expandtabs(4), max(1,width-6))
                return [(f'{index+1:>4}  ' if n==0 else '   ↪  ')+''.join(ch for ch,_ in part)
                        for n,part in enumerate(parts)]
            for one,two in zip_longest(wrap(left,i),wrap(right,j),fillvalue=''):
                yield one,two,tag!='equal'


def compare(terminal, draft, reference):
    w = terminal.window
    offset, previous = 0, None
    while True:
        height,width = w.getmaxyx()
        w.erase()
        if width >= 40 and height >= 8:
            half = (width-3)//2
            if half != previous:
                rows = list(comparison_rows(draft,reference,half-2))
                previous = half
            page = height-5
            offset = min(max(0,offset), max(0,len(rows)-page))
            terminal.put(0,2,'COMPARE  /  read only',terminal.attr('1;35'))
            terminal.put(2,1,' YOUR DRAFT ',terminal.attr('1;33') | curses.A_REVERSE)
            terminal.put(2,half+2,' REFERENCE ',terminal.attr('1;32') | curses.A_REVERSE)
            for y,(a,b,changed) in enumerate(rows[offset:offset+page],3):
                terminal.put(y,1,a,terminal.attr('33' if changed else '90'))
                terminal.put(y,half+1,'│',curses.A_DIM)
                terminal.put(y,half+2,b,terminal.attr('32' if changed else '90'))
            terminal.put(height-1,1,'Esc back · j/k scroll · PgUp/PgDn · Home/End')
        else:
            page, rows, previous = 1, [], None
            terminal.put(0,0,'Enlarge window · Esc back')
        w.refresh()
        key=w.get_wch()
        if key in ('\x1b','q','\x03',curses.KEY_F9): return
        if key in ('j',curses.KEY_DOWN): offset+=1
        if key in ('k',curses.KEY_UP): offset-=1
        if key==curses.KEY_NPAGE: offset+=page
        if key==curses.KEY_PPAGE: offset-=page
        if key in (curses.KEY_HOME,'g'): offset=0
        if key in (curses.KEY_END,'G'): offset=len(rows)
