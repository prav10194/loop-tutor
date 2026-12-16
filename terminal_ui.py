"""Small terminal renderer: semantic ANSI styles, safe text, and Python tokens."""
import builtins
import contextlib
import io
import keyword
import os
import re
import shutil
import sys
import textwrap
import tokenize


def safe_text(value):
    text = re.sub(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)', '', str(value))
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
    return ''.join(c for c in text if c in '\n\t' or c.isprintable())


def python_styles(source):
    lines = source.split("\n")
    styles = [[None]*len(line) for line in lines]
    previous = ''
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            kind = None
            if token.type == tokenize.NAME:
                if keyword.iskeyword(token.string):
                    kind = 'keyword'
                elif previous in ('def', 'class') or token.string in vars(builtins) or token.string == 'deque':
                    kind = 'function'
            elif token.type == tokenize.STRING:
                kind = 'string'
            elif token.type == tokenize.NUMBER:
                kind = 'number'
            elif token.type == tokenize.COMMENT:
                kind = 'muted'
            if kind:
                for row in range(token.start[0]-1, min(token.end[0], len(lines))):
                    start = token.start[1] if row == token.start[0]-1 else 0
                    end = token.end[1] if row == token.end[0]-1 else len(lines[row])
                    styles[row][start:end] = [kind]*(end-start)
            previous = token.string
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass  # An unfinished draft must still be readable.
    return styles


class Screen:
    COLORS = {
        'muted': '90', 'green': '32', 'bold': '1', 'heading': '1;34',
        'command': '4;36', 'error': '1;31', 'success': '1;32',
        'info': '34', 'keyword': '1;35', 'string': '32', 'number': '34',
        'function': '36', 'underline': '4',
    }

    def __init__(self, plain=False):
        self.tty = sys.stdout.isatty() and sys.stdin.isatty()
        self.color = self.tty and not plain and 'NO_COLOR' not in os.environ and os.environ.get('TERM') != 'dumb'

    def style(self, text, color='muted'):
        text = safe_text(text)
        return f'\033[{self.COLORS[color]}m{text}\033[0m' if self.color else text

    def input(self, prompt):
        return input(prompt)

    def editor_context(self):
        return contextlib.nullcontext()

    def width(self):
        return max(20, min(88, shutil.get_terminal_size((88, 24)).columns - 4))

    def rule(self):
        print('  ' + self.style('─' * self.width()))

    def heading(self, text):
        print()
        self.paragraph(text, 'heading')

    def paragraph(self, text, tone=None):
        # Sanitize first, then add only our own formatting. Wrap visible text,
        # not escape sequences or Markdown delimiters.
        for line in safe_text(text).expandtabs(4).splitlines():
            spans, parts, cursor, length = [], [], 0, 0
            for match in re.finditer(r'\*\*(.+?)\*\*|`([^`]+)`|__(.+?)__', line):
                prefix = line[cursor:match.start()]
                parts.append(prefix)
                length += len(prefix)
                content = next(g for g in match.groups() if g is not None)
                kind = 'bold' if match.group(1) is not None else 'command' if match.group(2) is not None else 'underline'
                spans.append((length, length + len(content), kind))
                parts.append(content)
                length += len(content)
                cursor = match.end()
            parts.append(line[cursor:])
            visible = ''.join(parts)
            styles = [tone] * len(visible)
            for start, end, kind in spans:
                styles[start:end] = [kind] * (end-start)
            position = 0
            for wrapped in textwrap.wrap(visible, self.width(), replace_whitespace=False):
                start = visible.find(wrapped, position)
                print('  ' + self._paint(wrapped, styles[start:start+len(wrapped)]))
                position = start + len(wrapped)
            if not visible:
                print()

    def _paint(self, text, styles):
        result, start = [], 0
        while start < len(text):
            end = start + 1
            while end < len(text) and styles[end] == styles[start]:
                end += 1
            result.append(self.style(text[start:end], styles[start]) if styles[start] else text[start:end])
            start = end
        return ''.join(result)

    def code(self, code, label='YOUR CODE', language='python', start_line=1):
        source = safe_text(code).expandtabs(4).rstrip('\n')
        lines = source.split('\n')
        styles = python_styles(source) if language in ('python', 'py') else [[None]*len(line) for line in lines]
        self.paragraph(label + (' · Python' if language in ('python', 'py') else ' · SQL' if language=='sql' else ''), 'muted')
        digits = len(str(start_line+len(lines)-1))
        available = max(8, self.width()-digits-4)
        for index, line in enumerate(lines):
            for offset in range(0, max(1, len(line)), available):
                number = str(index+start_line).rjust(digits) if offset == 0 else '↪'.rjust(digits)
                prefix = self.style(number+' │ ', 'muted')
                print('  '+prefix+self._paint(line[offset:offset+available], styles[index][offset:offset+available]))

    def check_result(self, result):
        self.heading('✓ Passed' if result['passed'] else 'Try one small fix')
        self.paragraph(result['message'], 'success' if result['passed'] else 'error')
        failure = result.get('failure', {})
        if failure.get('case'):
            self.paragraph('Test: '+failure['case'], 'muted')
        for key, label in [('input','Input'), ('expected','Expected'), ('actual','Your output')]:
            if key in failure:
                if key=='expected': label=failure.get('expectedLabel',label)
                self.paragraph('**'+label+'**')
                self.paragraph(failure[key])
        if failure.get('line'):
            self.paragraph(f"**Error at line {failure['line']}**", 'error')
            self.paragraph(failure.get('source', ''), 'error')
        if failure.get('printed'):
            self.paragraph('**Printed output**')
            self.paragraph(failure['printed'])
        shown=result.get('cases',[])
        if shown:
            self.paragraph('**Test cases**')
            for case in shown:
                self.paragraph(case['name'], 'muted')
                for key,label in [('input','Input'),('expected','Expected'),('actual','Your output'),('printed','Printed')]:
                    if case.get(key): self.paragraph(f'**{label}** {case[key]}')
            if result['checks']>len(shown):
                self.paragraph(f'... and {result["checks"]-len(shown)} more checks passed.', 'muted')
        if result.get('hint'): self.paragraph(result['hint'])

    def diagram(self, text):
        self.heading('Visual walkthrough')
        for line in safe_text(text).splitlines():
            print('    '+self.style(line, 'info'))

    def answer(self, text):
        fenced, block, language = False, [], ''
        for line in safe_text(text).splitlines():
            if line.strip().startswith('```'):
                if fenced:
                    self.code('\n'.join(block), 'EXAMPLE', language)
                    block = []
                else:
                    language = line.strip()[3:].strip().lower()
                fenced = not fenced
            elif fenced:
                block.append(line)
            elif re.match(r'^#{1,6}\s', line):
                self.heading(re.sub(r'^#{1,6}\s+', '', line))
            else:
                self.paragraph(line)
        if block:
            self.code('\n'.join(block), 'EXAMPLE', language)

    def lesson(self, session, api_key, model):
        if self.color:
            print('\033[2J\033[H', end='')
        print('\n  '+self.style('∞ loop', 'heading')+'  '+self.style('PRACTICE'))
        self.rule()
        self.heading(session.lesson['title'])
        self.paragraph(f"{session.lesson['difficulty']} · {session.lesson['pattern']} · {session.lesson.get('language','Python').upper()}", 'muted')
        total = len(session.navigation_sections)
        print()
        print('  '+self.style('● '*(session.step+1), 'green')+self.style('○ '*(total-session.step-1))+self.style(f'  {session.step+1} / {total}'))
        self.lesson_body(session)
        print()
        self.rule()
        notes = session.lesson.get('language') == 'notes'
        self.paragraph('`previous`  ·  `next`  ·  `write`  ·  `edit`  ·  '+('`done`' if notes else '`check`'))
        self.paragraph('`hint`  ·  `diagram`  ·  `show` / `hide`  ·  `help`')
        self.paragraph('Use complete for the reference and done to record a review.' if notes else
                       'Ask a question anytime. `run` tests your full solution; `quit` saves.')
        print()
        self.paragraph(f'Claude ready · {model}' if api_key else 'Offline notes · connect enables Claude questions', 'muted')

    def lesson_body(self, session):
        self.heading(session.section['title'])
        modern = session.lesson.get('format') == 'leetcode'
        language = session.lesson.get('language','python')
        if not (modern and session.is_walkthrough):
            self.paragraph(session.section['explanation'])
        print()
        if modern and session.section.get('kind') == 'problem':
            self.heading('Example')
            self.answer(session.section['example'])
            if session.section['extraExample']:
                self.heading('Another example')
                self.answer(session.section['extraExample'])
            self.heading('Your task' if language=='notes' else 'What to return')
            self.paragraph(session.section['contract'])
            print()
        elif modern and session.is_walkthrough:
            frames=session.lesson['walkthrough']
            frame=frames[session.data['frame']]
            self.heading(f"{session.data['frame']+1}/{len(frames)} · {frame['title']}")
            self.diagram(frame['diagram'])
            if session.data.get('show_code', True) and frame.get('code'):
                print()
                self.code(frame['code'], 'CODE FOR THIS FRAME', language=language, start_line=frame['lineStart'])
        elif session.is_complete_view or session.data.get('show_code', True):
            self.code(session.section['reference'], 'COMPLETE REFERENCE' if session.is_complete_view else 'THIS BLOCK' if modern else 'REFERENCE',
                      language=language, start_line=session.section.get('lineStart', 1))
            print()
        if session.step == 0:
            self.paragraph('**Your turn**')
            self.paragraph(session.section['task'])
            if modern:
                self.paragraph('Use `previous` and `next` to step through the example. Type `complete` for the reference.')
            if session.current_checked():
                self.paragraph('✓ Your complete draft passed local tests.' if modern else '✓ Your current draft passed its section checks.', 'success')
