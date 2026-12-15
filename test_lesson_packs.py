"""Checks that also run in the standalone distribution."""
import contextlib
import curses
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lesson_packs import DEMO, discover, load_pack
from practice_session import PracticeSession, progress
from problem_picker import Picker
from terminal_app import Terminal
from code_editor import Editor
from runner import run_checks


class Window:
    def __init__(self, keys=()):
        self.keys = iter(keys)
    def keypad(self, value): pass
    def getmaxyx(self): return 48, 170
    def get_wch(self): return next(self.keys)
    def move(self, y, x): pass
    def addstr(self, y, x, value, attr): pass
    def erase(self): pass
    def refresh(self): pass
    def timeout(self, value): pass


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.pack = json.loads(DEMO.read_text())
        self.lesson = load_pack(DEMO)[0]

    def write(self):
        path = self.home/'example.json'
        path.write_text(json.dumps(self.pack))
        return path

    def test_standalone_reference_and_empty_method(self):
        self.assertTrue(run_checks(self.lesson, [self.lesson['reference']], 0, True)['passed'])
        result = run_checks(self.lesson, [self.lesson['starter']], 0, True)
        self.assertFalse(result['passed'])
        self.assertIn('empty', result['message'])
        self.assertEqual(len(self.lesson['walkthrough']), 3)

    def test_invalid_files_do_not_open_or_run_code(self):
        item = self.pack['lessons'][0]
        marker = self.home/'unexpected'
        item['code'] = f'open({str(marker)!r}, "w").close()\n'+item['code']
        lesson = load_pack(self.write())[0]
        self.assertFalse(marker.exists())
        self.assertNotIn('unexpected', lesson['starter'])
        for field, value in [('id','../outside'),('tests',[]),('sections',[None]),
                             ('walkthrough',[{'lines':[0,99]}]),('code','oops =')]:
            before = item[field]
            item[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                load_pack(self.write())
            item[field] = before
        self.pack['lessons'].append(item)
        with self.assertRaisesRegex(ValueError,'Duplicate'): load_pack(self.write())
        self.assertFalse(marker.exists())

    def test_discovery_reload_and_isolated_progress(self):
        rows, events = progress(self.home, [self.lesson])
        connection = dict(key='', settings_home=self.home, pack_folder=self.home)
        picker = Picker(Window(), rows, events, False, connection=connection)
        picker.open_packs()
        self.assertFalse(picker.options)
        picker.back()
        self.pack['id'] = 'new-trail'
        other = self.write()
        self.assertEqual(discover(self.home), [other])
        picker.open_packs()
        other.write_text('{')
        picker.load_selected()
        self.assertTrue(picker.loading)
        self.assertIn('example.json', picker.error)
        self.write()
        picker.load_selected()
        a = PracticeSession(self.home, self.lesson)
        b = PracticeSession(self.home, connection['active_lessons'][0])
        a.write_draft(self.lesson['reference'])
        self.assertNotEqual(a.directory,b.directory)
        self.assertEqual(b.draft_code(), self.lesson['starter'])

    def test_return_to_search_and_current_row(self):
        lessons = [self.lesson, dict(self.lesson, id='other', title='Higher stop')]
        rows, events = progress(self.home, lessons)
        connection = dict(key='')
        picker = Picker(Window(list('high')+[curses.KEY_DOWN,'\n']), rows, events, False, connection=connection)
        chosen = picker.run()
        resumed = Picker(Window(), rows, events, False, initial=chosen, connection=connection)
        self.assertEqual((resumed.query, resumed.selected), ('high', 1))
        self.assertEqual(resumed.entries()[1]['lesson']['id'], 'other')
        direct = Picker(Window(), rows, events, False, initial='other')
        self.assertEqual((direct.topic,direct.selected), ('Arrays',1))

    def test_old_untouched_template_migrates_but_edits_survive(self):
        session = PracticeSession(self.home,self.lesson)
        original = self.lesson['starter']+'        raise NotImplementedError("Write your solution here")\n'
        session.draft_path().write_text(original)
        self.assertEqual(PracticeSession(self.home,self.lesson).draft_code(),self.lesson['starter'])
        session.draft_path().write_text(original+'        # keep my note\n')
        self.assertEqual(PracticeSession(self.home,self.lesson).draft_code(),original+'        # keep my note\n')

    def test_failed_load_does_not_replace_active_pack(self):
        rows, events = progress(self.home, [self.lesson])
        connection = dict(key='', settings_home=self.home, pack_folder=self.home, active_lessons=[self.lesson])
        self.write().write_text('{"version":1,"id":"../invalid"}')
        picker = Picker(Window(), rows, events, False, connection=connection)
        picker.open_packs()
        picker.load_selected()
        self.assertEqual(picker.rows, rows)
        self.assertEqual(connection['active_lessons'], [self.lesson])
        self.assertTrue(picker.back())
        self.assertTrue(picker.choosing_topic)

    def test_click_step_and_fast_escape_save(self):
        session = PracticeSession(self.home,self.lesson)
        keys = list('return ')+[curses.KEY_MOUSE,'0','\x1b','S']
        terminal = Terminal(Window(keys),session,{'key':''},False)
        with patch('sys.__stdout__',io.StringIO()), contextlib.redirect_stdout(terminal), \
             patch('curses.getmouse',return_value=(0,6,8,0,curses.BUTTON1_PRESSED)):
            Editor(terminal).run()
        self.assertEqual(session.step,1)
        self.assertEqual(session.draft_code(),self.lesson['starter']+'        return 0\n')
