import curses
import io
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from dashboard import summary
from code_editor import Buffer, Editor
from editor_tools import type_char, toggle_comment, brackets, comparison_rows
from lesson_packs import load_pack, PACKS, DEMO
from practice_session import PracticeSession, progress
from problem_picker import Picker
from runner import run_checks
from terminal_app import Terminal
from test_lesson_packs import Window


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.lesson=load_pack(DEMO)[0]

    def test_type_and_undo(self):
        b=Buffer('')
        for ch in 'f({"a": [1]})': type_char(b,ch)
        self.assertEqual(b.text,'f({"a": [1]})\n')
        self.assertEqual(brackets('f(")") # (')[(0,1)],(0,5))
        toggle_comment(b)
        self.assertTrue(b.text.startswith('# f('))
        toggle_comment(b)
        self.assertEqual(b.text,'f({"a": [1]})\n')
        b.undo()
        self.assertTrue(b.text.startswith('# f('))
        b=Buffer('')
        type_char(b,'(')
        b.backspace()
        self.assertEqual(b.text,'\n')

    def test_comparison_aligns_after_insert(self):
        rows=list(comparison_rows('one\nextra\ntwo','one\ntwo',30))
        self.assertEqual([r[2] for r in rows],[False,True,False])
        self.assertEqual(rows[1][1],'')
        self.assertTrue(rows[2][1].endswith('two'))

    def test_recovery_save_discard_and_conflict(self):
        session=PracticeSession(self.home,self.lesson)
        def edit():
            t=Terminal(Window(),session,{'key':''},False)
            t.text='lesson'
            return Editor(t)
        editor=edit()
        editor.buffer.insert('return 123')
        editor.sync_recovery()
        self.assertEqual(session.draft_code(), self.lesson['starter'])
        resumed=edit()
        self.assertEqual(resumed.buffer.text,editor.buffer.text)
        self.assertTrue(resumed.buffer.dirty)
        resumed.exit_choice('d')
        self.assertFalse(edit().buffer.dirty)
        resumed=edit()
        resumed.buffer.insert('return 55')
        resumed.sync_recovery()
        edit().save()
        self.assertTrue(session.draft_code().endswith('return 55\n'))
        self.assertFalse(resumed.recovery.exists())
        editor=edit()
        editor.buffer.insert('# note')
        editor.sync_recovery()
        session.write_draft('# external')
        self.assertTrue(edit().autosave_blocked)
        self.assertEqual(session.draft_code(),'# external\n')

    def test_daily_counts_and_streak(self):
        rows=[dict(lesson={'id':id}) for id in ('a','b','c')]
        events=[dict(id=id,kind=kind,at=f'2026-10-{day:02d}T12:00:00') for id,kind,day in
                [('a','tested',1),('a','reviewed',1),('a','tested',2),('b','reviewed',3)]]
        first=summary(rows,events,date(2026,10,4))
        self.assertEqual((first['solved'],first['reviewed'],first['streak']),(1,1,3))
        self.assertEqual(first['due'],[rows[1]])
        self.assertEqual(summary(rows,events,date(2026,10,5))['due'],[rows[1],rows[0]])

    def test_navigation_search_and_continue(self):
        lessons=[dict(self.lesson,id=str(i),title=title,topic=title) for i,title in enumerate(['Apples','Jam','Kiwi'])]
        PracticeSession(self.home,lessons[1])
        rows,events=progress(self.home,lessons)
        def pick(keys):
            return Picker(Window(keys),rows,events,False).run()
        self.assertEqual(pick('j\n\n'),'1')
        self.assertEqual(pick('Gkgg\n\n'),'0')
        self.assertEqual(pick('/kiwi\n'),'2')
        self.assertEqual(pick('?\x1bC'),'1')
        self.assertIn(pick('R'),['0','1','2'])
        self.assertEqual(pick('D\x1bC'),'1')

    def test_sql_and_notes(self):
        sql=load_pack(PACKS/'sql.json')[0]
        self.assertTrue(run_checks(sql,[sql['reference']],0,True)['passed'])
        for bad in ('SELECT 1','DROP TABLE visits','DELETE FROM visits'):
            self.assertFalse(run_checks(sql,[bad],0,True)['passed'])
        notes=load_pack(PACKS/'systems.json')[0]
        session=PracticeSession(self.home,notes)
        session.write_draft('Different approach')
        self.assertEqual(session.export().suffix,'.txt')
        session.reset_draft()
        session.undo_reset()
        self.assertEqual(session.draft_code(),'Different approach\n')
        self.assertFalse(run_checks(notes,['anything'],0,True)['passed'])

    def test_custom_palette(self):
        from appearance import palette_overrides
        path=self.home/'palette.json'
        with patch.dict('os.environ', {'LOOP_TUTOR_PALETTE':str(path)}):
            self.assertEqual(palette_overrides('dark'),{})
            path.write_text('{"dark":{"search":215,"selection":-1,"text":true}}')
            self.assertEqual(palette_overrides('dark'),{'search':215})
            self.assertEqual(palette_overrides('dusk'),{})

    def test_each_python_pack_passes(self):
        for name in ('python','trail'):
            lesson=load_pack(PACKS/(name+'.json'))[0]
            self.assertTrue(run_checks(lesson,[lesson['reference']],0,True)['passed'])

    def test_header_spacing_and_search_hit_area(self):
        rows,events=progress(self.home,[self.lesson])
        for height,search_y,action_y,first_y in [(48,5,7,11),(18,4,5,8)]:
            w=Window([curses.KEY_MOUSE,'k','\x1b','C'])
            w.getmaxyx=lambda:(height,170)
            picker=Picker(w,rows,events,False)
            picker.draw()
            self.assertEqual(picker.search_y,search_y)
            self.assertEqual(picker.actions[2,action_y],'C')
            self.assertEqual(picker.list_rows[first_y],0)
            with patch('problem_picker.left_click',return_value=(10,search_y)):
                self.assertEqual(picker.run(),self.lesson['id'])

    def test_prompt_and_click_shortcuts(self):
        session=PracticeSession(self.home,self.lesson)
        for key,action in [('w','write'),('r','run')]:
            w=Window([key,'\n',curses.KEY_MOUSE])
            t=Terminal(w,session,{'key':''},False)
            lines={}
            w.erase=lines.clear
            w.addstr=lambda y,x,c,a:lines.__setitem__((y,x),c)
            line=lambda y:''.join(lines.get((y,x),' ') for x in range(170))
            prompts=[]
            w.refresh=lambda:prompts.append(line(46))
            self.assertEqual(t.read('›',remember=True),key)
            self.assertIn(key+'  '+action.title(),line(1))
            self.assertTrue(any('Enter  to '+action in text for text in prompts))
            point=next(pt for pt,label in t.actions.items() if label==key)
            with patch('terminal_app.left_click',return_value=point):
                self.assertEqual(t.read('›',remember=True),key)
            self.assertNotIn('Enter  to',line(46))

    def test_custom_case_and_printed_debug_output(self):
        session=PracticeSession(self.home,self.lesson)
        session.add_custom_test([[2,-1]],2)
        self.assertEqual(PracticeSession(self.home,self.lesson).custom_tests()[-1]['expected'],2)
        code=self.lesson['reference'].replace('return best','print("height", best)\n        return best')
        result=run_checks(session.check_lesson(),[code],0,True)
        self.assertTrue(result['passed'],result)
        case=result['cases'][-1]
        self.assertEqual((case['input'],case['expected'],case['actual']),('changes = [2, -1]','2','2'))
        self.assertIn('height 2',case['printed'])
        wrong=session.check_lesson()
        wrong['tests'][-1]['expected']=3
        failure=run_checks(wrong,[code],0,True)
        self.assertEqual(failure['failure']['case'],'Your test 1')
        self.assertIn('height 2',failure['failure']['printed'])
