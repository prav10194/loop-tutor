from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import tempfile


def assemble_solution(parts):
    return ('from collections import deque\n\n' +
            '\n\n\n'.join(part.strip() for part in parts) +
            '\n\n\nclass Solution:\n    def orangesRotting(self, grid):\n        return oranges_rotting(grid)\n')


def complete_section(lesson):
    if lesson.get('format') == 'leetcode':
        return {'id':'complete','title':'Reference notes' if lesson.get('language')=='notes' else 'Complete solution',
                'explanation':lesson['sourceNote'] if lesson.get('packId') else lesson['sourceNote']+' This is the full LeetCode submission. '+
                    'Time: '+lesson.get('timeComplexity','')+'; space: '+lesson.get('spaceComplexity','')+'.',
                'reference':lesson['reference'],
                'task':'`write` edits your solution; `code` shows your draft; `run` tests it. `done` marks this problem reviewed. `problems` returns to the picker.',
                'hint':lesson['sections'][1]['hint'],'diagram':lesson['sections'][-1]['diagram']}
    return {
        'id': 'complete', 'title': 'Complete solution',
        'explanation': 'All four steps together: collect the sources, spread to neighbors, process one minute, then return the result. This is the complete reference solution, including the LeetCode entry point.',
        'reference': assemble_solution(s['reference'] for s in lesson['sections']),
        'task': 'Scroll to read the full code. `code` shows your assembled drafts; `run` tests them. Use `previous` to return to editing, or `restart` for another pass.',
        'hint': 'Follow the calls from oranges_rotting to collect_sources, rot_one_minute, and spread_neighbors. Each queue layer is one minute.',
        'diagram': lesson['sections'][-1]['diagram'],
    }


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as handle:
            name = handle.name
            handle.write(text)
        os.replace(name,path)
    finally:
        if name and Path(name).exists():
            Path(name).unlink()


class Session:
    def __init__(self, home, lesson):
        self.lesson = lesson
        self.directory = Path(home).expanduser()/lesson['id']
        self.directory.mkdir(parents=True,exist_ok=True)
        self.path = self.directory/'session.json'
        self.data = {'step':0,'show_code':True,'history':[],'checked':{},'last_check':None,'version':lesson['version']}
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text())
                if not isinstance(saved,dict):
                    raise ValueError('Expected a session object')
                self.data.update(saved)
            except (ValueError,OSError) as error:
                raise ValueError(f'Could not read {self.path}. Your draft files are intact. Move this session.json aside to start fresh.') from error
        if type(self.data['step']) is not int or not 0 <= self.data['step'] <= len(lesson['sections']):
            self.data['step'] = 0
        self.data['history'] = [t for t in self.data.get('history',[]) if isinstance(t,dict) and
                                all(k in t for k in ('question','answer','section')) and
                                isinstance(t['question'],str) and isinstance(t['answer'],str)][-12:]
        if self.data.get('version') != lesson['version'] or not isinstance(self.data.get('checked'),dict):
            self.data['checked'] = {}
            self.data['last_check'] = None
        self.data['version'] = lesson['version']
        for index, section in enumerate(lesson['sections']):
            if not self.draft_path(index).exists():
                atomic_write(self.draft_path(index),section['starter'])

    @property
    def step(self):
        return self.data['step']

    @property
    def section(self):
        return complete_section(self.lesson) if self.is_complete_view else self.lesson['sections'][self.step]

    @property
    def is_complete_view(self):
        return self.step == len(self.lesson['sections'])

    @property
    def navigation_sections(self):
        return self.lesson['sections'] + [complete_section(self.lesson)]

    def draft_path(self,index=None):
        index = self.step if index is None else index
        if index == len(self.lesson['sections']):
            raise ValueError('The complete solution is a reading section. Use previous to edit a practice section.')
        return self.directory/f"{index+1:02d}-{self.lesson['sections'][index]['id']}.py"

    def draft_code(self):
        return self.drafts()[self.step]

    def drafts(self):
        values = []
        for i in range(len(self.lesson['sections'])):
            path = self.draft_path(i)
            if path.stat().st_size > 64_000:
                raise ValueError(f'{path.name} is too large for a practice section (64 KB limit).')
            values.append(path.read_text())
        return values

    def write_draft(self,code):
        if not code.strip():
            raise ValueError('Empty draft was not saved; your previous draft is still here.')
        if len(code.encode()) > 64_000:
            raise ValueError('Draft is too large (64 KB limit).')
        atomic_write(self.draft_path(),code.rstrip()+'\n')
        self.data['checked'].pop(self.section['id'],None)
        self.data['last_check'] = None
        self.save()

    def move(self,delta):
        old = self.step
        self.data['step'] = max(0,min(len(self.lesson['sections']),old+delta))
        self.save()
        return old != self.step

    def save(self):
        self.data['history'] = self.data['history'][-12:]
        atomic_write(self.path,json.dumps(self.data,ensure_ascii=False,indent=2)+'\n')

    def fingerprint(self):
        return hashlib.sha256('\n\n'.join(self.drafts()).encode()).hexdigest()

    def last_check(self):
        result = self.data.get('last_check')
        return result if isinstance(result,dict) and result.get('fingerprint') == self.fingerprint() else None

    def record_check(self,result,complete):
        self.data['last_check'] = {**result,'fingerprint':self.fingerprint(),'section':self.step+1,'scope':'complete solution' if complete else 'current section with reference helpers'}
        if result['passed']:
            indices = range(len(self.lesson['sections'])) if complete else [self.step]
            for i in indices:
                self.data['checked'][self.lesson['sections'][i]['id']] = hashlib.sha256(self.drafts()[i].encode()).hexdigest()
        self.save()

    def current_checked(self):
        if self.is_complete_view:
            result = self.last_check() or {}
            return result.get('scope') == 'complete solution' and result.get('passed', False)
        return self.data['checked'].get(self.section['id']) == hashlib.sha256(self.drafts()[self.step].encode()).hexdigest()

    def full_code(self):
        return assemble_solution(self.drafts())

    def export(self):
        target = self.directory/'solution.py'
        atomic_write(target,self.full_code())
        return target
