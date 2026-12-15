"""App-local appearance; never changes the user's Terminal profile."""
import curses
import json
from pathlib import Path
import os
import tempfile

THEMES = ('terminal', 'dark', 'light', 'forest', 'dusk')


def load_theme(home):
    try:
        data = json.loads((Path(home)/'settings.json').read_text())
        theme = data.get('theme') if isinstance(data, dict) else None
        return theme if theme in THEMES else 'terminal'
    except (OSError, ValueError):
        return 'terminal'


def save_theme(home, theme):
    if theme not in THEMES:
        raise ValueError('Choose a theme from '+', '.join(THEMES))
    target = Path(home)/'settings.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    # Preserve other preferences and refuse to replace an unreadable settings file.
    data = json.loads(target.read_text()) if target.exists() else {}
    if not isinstance(data, dict):
        raise ValueError('Settings file is not an object; appearance was not saved.')
    data['theme'] = theme
    fd, name = tempfile.mkstemp(prefix='.settings-', dir=target.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, indent=2)
            stream.write('\n')
        os.replace(name, target)
    finally:
        if os.path.exists(name): os.unlink(name)


def palette_overrides(theme):
    # Optional per-theme overrides. Keep the last usable defaults on bad input.
    path = os.environ.get('LOOP_TUTOR_PALETTE')
    if not path:
        return {}
    try:
        data = json.loads(Path(path).expanduser().read_text()).get(theme, {})
        return {k: v for k,v in data.items() if type(v) is int and 0 <= v <= 255}
    except (OSError, ValueError, AttributeError):
        return {}


def apply_theme(window, theme, enabled):
    """Return semantic ANSI-to-curses colors, including the base foreground."""
    if not enabled or not curses.has_colors():
        return {}
    curses.start_color()
    try:
        curses.use_default_colors()
        default = -1
    except curses.error:
        default = curses.COLOR_BLACK
    custom = {}
    if theme == 'terminal':
        bg, fg = default, -1 if default == -1 else curses.COLOR_WHITE
        values = [curses.COLOR_RED, curses.COLOR_GREEN, curses.COLOR_BLUE,
                  curses.COLOR_MAGENTA, curses.COLOR_CYAN, fg]
    elif getattr(curses, 'COLORS', 8) >= 256:
        bg, fg, values = {
            'dark': (234,252,[203,114,111,177,81,245]),
            'light': (255,235,[160,28,25,91,30,242]),
            'forest': (22,255,[217,157,159,225,121,250]),
            'dusk': (17,255,[210,121,153,219,183,249]),
        }[theme]
        custom = palette_overrides(theme)
        bg, fg = custom.get('background', bg), custom.get('text', fg)
        keys = ('error','success','heading','accent','selection','muted')
        values = [custom.get(key, value) for key,value in zip(keys,values)]
    else:
        bg, fg = (curses.COLOR_BLACK, curses.COLOR_WHITE) if theme != 'light' else (curses.COLOR_WHITE, curses.COLOR_BLACK)
        values = [curses.COLOR_RED, curses.COLOR_GREEN, curses.COLOR_BLUE,
                  curses.COLOR_MAGENTA, curses.COLOR_CYAN, fg]
    colors = {}
    for number, (key, color) in enumerate(zip(('31','32','34','35','36','90','base'), values+[fg]), 1):
        curses.init_pair(number, color, bg)
        colors[key] = curses.color_pair(number)
    if getattr(curses, 'COLOR_PAIRS', 256) > 8:
        amber = curses.COLOR_YELLOW
        if theme != 'terminal' and getattr(curses, 'COLORS', 8) >= 256:
            amber = 221 if theme != 'light' else 130
        curses.init_pair(8, custom.get('search', amber), bg)
        colors['33'] = curses.color_pair(8)
    if (theme != 'terminal' and getattr(curses,'COLORS',8)>=256
            and getattr(curses,'COLOR_PAIRS',0)>9):
        line_bg = {'dark':237,'light':253,'forest':23,'dusk':24}[theme]
        curses.init_pair(9,fg,custom.get('activeLine',line_bg))
        colors['line']=curses.color_pair(9)
    window.bkgd(' ', colors['base'])
    return colors
