"""One LeetCode submission per problem, with local review/test history."""
from datetime import datetime, timezone
import hashlib
import json
import uuid
from pathlib import Path
from session import Session, atomic_write, complete_section


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def local_day(value):
    try:
        return datetime.fromisoformat(value).astimezone().date()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def state_path(home, lesson):
    base = Path(home).expanduser()
    if lesson.get('packId'):
        base = base/'packs'/lesson['packId']
    return base/lesson['id']/'leetcode-v1'/'session.json'


def progress(home, lessons):
    rows, recent = [], []
    for lesson in lessons:
        path = state_path(home,lesson)
        data, warning = {}, None
        if path.exists():
            try:
                data = json.loads(path.read_text())
                if not isinstance(data,dict): raise ValueError('Expected an object')
            except (ValueError,OSError):
                data = {}; warning = 'Progress unreadable; drafts preserved'
        events = data.get('completions',[])
        if not isinstance(events,list): events=[]
        valid = [e for e in events if isinstance(e,dict) and e.get('kind') in ('reviewed','tested') and local_day(e.get('at')) is not None]
        for e in valid:
            recent.append({**e,'id':lesson['id'],'title':lesson['title']})
        latest = max(valid,key=lambda e:e['at']) if valid else None
        rows.append({'lesson':lesson,'opened':data.get('last_opened_at') if isinstance(data.get('last_opened_at'),str) else '',
                     'status':('Passed tests' if any(e['kind']=='tested' for e in valid) else 'Reviewed') if latest else ('In progress' if data else 'New'),
                     'at':latest['at'] if latest else None,'warning':warning})
    recent.sort(key=lambda e:e['at'],reverse=True)
    return rows,recent


class PracticeSession(Session):
    def __init__(self, home, lesson):
        self.lesson = lesson
        self.directory = state_path(home,lesson).parent
        self.path = self.directory/'session.json'
        self.directory.mkdir(parents=True,exist_ok=True)
        self.data = {'step':0,'frame':0,'show_code':True,'history':[],'checked':{},'last_check':None,
                     'version':lesson['version'],'completions':[],'last_opened_at':utc_now()}
        if self.path.exists():
            try:
                saved=json.loads(self.path.read_text())
                if not isinstance(saved,dict): raise ValueError('Expected an object')
                if saved.get('navigationVersion', 1) == 1 and lesson.get('navigationVersion') == 2:
                    # Preserve the current teaching block, walkthrough frame, or
                    # complete view when inserting the new introductory section.
                    old_step = saved.get('step', 0)
                    if type(old_step) is int and 0 <= old_step < len(lesson['sections']):
                        saved['step'] = old_step + 1
                    for event in saved.get('history', []) if isinstance(saved.get('history'), list) else []:
                        if isinstance(event, dict) and type(event.get('section')) is int:
                            event['section'] += 1
                    last = saved.get('last_check')
                    if isinstance(last, dict) and type(last.get('section')) is int:
                        last['section'] += 1
                self.data.update(saved)
            except (ValueError,OSError) as error:
                raise ValueError(f'Cannot read {self.path}. Your draft is preserved; move this session file aside to recover.') from error
        if type(self.data['step']) is not int or not 0 <= self.step <= len(lesson['sections']): self.data['step']=0
        if type(self.data.get('frame')) is not int: self.data['frame']=0
        self.data['frame']=max(0,min(self.data['frame'],len(lesson['walkthrough'])-1))
        if self.data.get('version') != lesson['version']:
            self.data['checked']={}; self.data['last_check']=None
        if not isinstance(self.data.get('checked'),dict): self.data['checked']={}
        self.data['version']=lesson['version']
        self.data['navigationVersion']=lesson.get('navigationVersion', 1)
        for key in ('history','completions'):
            if not isinstance(self.data.get(key),list): self.data[key]=[]
        self.data['history']=[t for t in self.data['history'] if isinstance(t,dict) and all(k in t for k in ('question','answer','section')) and isinstance(t['question'],str) and isinstance(t['answer'],str)][-12:]
        self.data['last_opened_at']=utc_now()
        path = self.draft_path()
        if not path.exists():
            atomic_write(path, lesson['starter'])
        elif path.stat().st_size <= 64000:
            old = lesson['starter'] + '        raise NotImplementedError("Write your solution here")\n'
            if path.read_bytes() == old.encode():
                atomic_write(path, lesson['starter'])
        self.save()

    @property
    def is_walkthrough(self):
        return not self.is_complete_view and self.section.get('kind')=='walkthrough'

    def draft_path(self,index=None):
        suffix = {'notes':'.txt','sql':'.sql'}.get(self.lesson.get('language'),'.py')
        return self.directory/('solution'+suffix)

    def draft_code(self):
        path=self.draft_path()
        if path.stat().st_size>64_000: raise ValueError('Draft exceeds 64 KB.')
        return path.read_text()

    def drafts(self):
        return [self.draft_code()]

    def write_draft(self,code):
        if (not code.strip() and self.lesson.get('language')!='notes') or len(code.encode())>64_000: raise ValueError('Draft must contain code and fit within 64 KB.')
        atomic_write(self.draft_path(),code if code==self.lesson['starter'] else code.rstrip()+'\n')
        self.data['last_check']=None; self.data['checked']={}
        self.save()

    def reset_draft(self):
        # Save the previous attempt first. A failed backup must never clear code.
        previous = self.draft_code()
        backup = self.directory/'backups'/f'{uuid.uuid4().hex}{self.draft_path().suffix}'
        atomic_write(backup, previous)
        self.write_draft(self.lesson['starter'])
        self.data.update(step=0, frame=0, last_reset_backup=backup.name)
        self.save()
        return backup

    def undo_reset(self):
        name = self.data.get('last_reset_backup')
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(self.draft_path().suffix):
            raise ValueError('No reset backup to restore for this problem.')
        backup = self.directory/'backups'/name
        if not backup.is_file():
            raise ValueError('The reset backup is missing; your current draft was kept.')
        code = backup.read_text()
        self.write_draft(code)
        self.data.pop('last_reset_backup', None)
        self.save()

    def move(self,delta):
        if self.is_walkthrough:
            frame=self.data['frame']+delta
            if 0 <= frame < len(self.lesson['walkthrough']):
                self.data['frame']=frame; self.save(); return True
        old=self.step
        self.data['step']=max(0,min(len(self.lesson['sections']),old+delta))
        if self.is_walkthrough:
            self.data['frame']=0 if delta>0 else len(self.lesson['walkthrough'])-1
        self.save()
        return old != self.step

    def jump_complete(self):
        self.data['step']=len(self.lesson['sections']); self.save()

    def jump_walkthrough(self):
        self.data['step']=len(self.lesson['sections'])-1; self.data['frame']=0; self.save()

    def custom_tests(self):
        path=self.directory/'custom-tests.json'
        if not path.exists(): return []
        data=json.loads(path.read_text())
        if not isinstance(data,list): raise ValueError('Custom tests file must be a JSON list.')
        return data

    def add_custom_test(self,args,expected):
        if len(args)!=len(self.lesson['params']):
            raise ValueError(f'Enter {len(self.lesson["params"])} arguments in method order.')
        if len(json.dumps([args,expected],ensure_ascii=False).encode())>8192:
            raise ValueError('Keep a custom test under 8 KB.')
        tests=self.custom_tests()
        if len(tests)>=30: raise ValueError('This problem already has 30 custom tests.')
        tests.append({'name':f'Your test {len(tests)+1}', 'args':args, 'expected':expected})
        atomic_write(self.directory/'custom-tests.json',json.dumps(tests,ensure_ascii=False,indent=2)+'\n')
        return len(tests)

    def check_lesson(self):
        lesson=dict(self.lesson)
        lesson['tests']=self.lesson['tests']+self.custom_tests()
        return lesson

    def record_check(self,result,complete=True):
        self.data['last_check']={**result,'fingerprint':self.fingerprint(),'section':self.step+1,'scope':'complete solution'}
        if result['passed']: self.mark_completed('tested')
        self.save()

    def mark_completed(self,kind='reviewed'):
        if kind not in ('reviewed','tested'): raise ValueError('Unknown completion type')
        event={'at':utc_now(),'kind':kind,'fingerprint':self.fingerprint()}
        events=self.data['completions']
        # Rechecking unchanged code should not flood the recent list.
        if not events or not isinstance(events[-1],dict) or any(events[-1].get(k)!=event[k] for k in ('kind','fingerprint')) or local_day(events[-1].get('at')) != local_day(event['at']):
            events.append(event)
        self.data['completions']=events[-50:]
        self.save()

    def current_checked(self):
        return bool((self.last_check() or {}).get('passed'))

    def full_code(self):
        return self.draft_code()

    def export(self):
        target=self.directory/('submission'+self.draft_path().suffix)
        atomic_write(target,self.full_code())
        return target
