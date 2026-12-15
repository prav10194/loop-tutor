"""Problem selection and recent completions, without opening any learner drafts."""
import curses
import random
from dashboard import summary, bar
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from practice_session import progress
from terminal_app import Terminal, fullscreen_window, left_click
from lesson_packs import discover, load_pack, PACKS
from terminal_ui import safe_text


def stamp(value):
    if not value: return ''
    try: return datetime.fromisoformat(value).astimezone().strftime('%b %d, %I:%M %p')
    except ValueError: return ''


def recent_problems(rows,events):
    order=list(dict.fromkeys(e['id'] for e in events))
    by_id={r['lesson']['id']:r for r in rows}
    return [by_id[id] for id in order if id in by_id]


def topic_name(lesson):
    topic = lesson.get('topic', 'Other')
    if lesson.get('packId'): return topic
    if topic == 'BFS' or lesson.get('pattern', '').startswith('Grid DFS'):
        return 'Grid BFS / DFS'
    return {'Trees':'Trees · BFS / DFS', 'Array':'Arrays', 'String':'Strings'}.get(topic, topic)


TOPIC_ORDER = (
    'Arrays', 'Strings', 'Hashing', 'Sorting',
    'Two Pointers', 'Sliding Window', 'Binary Search', 'Matrix',
    'Stack', 'Queue', 'Trees · BFS / DFS', 'Heap',
    'Backtracking', 'Grid BFS / DFS', 'Graphs',
    'Greedy', 'Dynamic Programming', 'Math', 'Bit Manipulation',
)


def topic_groups(rows):
    available = {topic_name(row['lesson']) for row in rows}
    names = [name for name in TOPIC_ORDER if name in available]
    names.extend(sorted(available.difference(TOPIC_ORDER), key=str.casefold))
    groups = []
    for name in names:
        members = [row for row in rows if topic_name(row['lesson']) == name]
        completed = sum(bool(row['at']) for row in members)
        unit = 'problem' if len(members) == 1 else 'problems'
        groups.append({'topic':name, 'title':name, 'done':completed, 'total':len(members), 'detail':f'{len(members)} {unit} · {completed} completed'})
    return groups + [{'topic':'__all__', 'title':'All problems', 'detail':f'Browse all {len(rows)} problems'}]


class Picker(Terminal):
    def __init__(self,window,rows,events,color=True,recent=False,initial=None,connection=None):
        super().__init__(window,SimpleNamespace(),connection if connection is not None else {'key':''},color)
        self.rows,self.events=rows,events
        self.query=''; self.selected=0; self.recent=recent; self.topic=None
        self.groups = topic_groups(rows)
        self.stats = summary(rows, events)
        self.revision = self.searching = self.pending_g = False
        self.loading = False
        self.error = ''
        self.options = []
        self.list_rows = {}
        if initial:
            context = self.connection.get('picker_context', {})
            if not recent:
                current = next((r for r in rows if r['lesson']['id']==initial), None)
                if current:
                    self.topic = context.get('topic', topic_name(current['lesson']))
                    self.query = context.get('query', '')
                    self.recent = context.get('recent', False)
                    self.revision = context.get('revision',False)
                    if self.revision and not self.stats['due']:
                        self.revision = False
                        self.topic = topic_name(current['lesson'])
            self.selected = next((i for i,r in enumerate(self.filtered()) if r['lesson']['id']==initial),0)

    def open_packs(self):
        self.before_load = self.selected
        self.loading = True
        self.error = ''
        self.selected = 0
        self.options = []
        if self.connection.get('builtin') is not None:
            self.options.append({'title':'Built-in library', 'detail':'Return to the original lessons', 'path':None})
        folder = self.connection.get('pack_folder', PACKS)
        self.options.extend({'title':p.name, 'detail':'Open lesson pack', 'path':p} for p in discover(folder))

    def load_selected(self):
        if not self.options:
            return
        path = self.options[self.selected]['path']
        try:
            lessons = load_pack(path) if path else self.connection['builtin']
        except ValueError as error:
            self.error = str(error)
            return
        self.connection['active_lessons'] = lessons
        self.connection.pop('picker_context', None)
        self.rows, self.events = progress(self.connection.get('settings_home', Path.home()/'.loop-tutor'), lessons)
        self.groups = topic_groups(self.rows)
        self.stats = summary(self.rows, self.events)
        self.searching = self.revision = False
        self.topic = None
        self.query = self.error = ''
        self.selected = 0
        self.recent = self.loading = False
        self.connection['library_changed'] = True

    def filtered(self):
        rows=recent_problems(self.rows,self.events) if self.recent else self.rows
        if self.revision:
            rows = self.stats['due']
        elif not self.recent and self.topic not in (None, '__all__'):
            rows=[r for r in rows if topic_name(r['lesson'])==self.topic]
        words=self.query.lower().split()
        return [r for r in rows if all(word in (r['lesson']['title']+' '+r['lesson']['pattern']+' '+r['lesson']['difficulty']+' '+topic_name(r['lesson'])).lower() for word in words)]

    @property
    def choosing_topic(self):
        return not self.recent and not self.revision and self.topic is None and not self.query

    def entries(self):
        if self.loading: return self.options
        return self.groups if self.choosing_topic else self.filtered()

    def back(self):
        if self.loading:
            self.loading = False
            self.error = ''
            self.selected = self.before_load
            return True
        if self.recent or self.revision:
            self.recent = self.revision = False
            self.selected = 0
            self.query = ''
            return True
        if self.query:
            self.query=''; self.selected=0; return True
        if self.topic is not None and not self.recent:
            old=self.topic; self.topic=None
            self.selected=next((i for i,g in enumerate(self.groups) if g['topic']==old),0)
            return True
        return False

    def dashboard(self,width,actions_y):
        s = self.stats
        n = len(self.rows)
        items = [(f"{s['solved']}/{n} solved",'1;32'), (f"{s['reviewed']} reviewed",'35'),
                 (f"{len(s['due'])} due",'1;33'), (f"{s['streak']}-day streak",'1')]
        x=2
        for label,tone in items:
            if x+len(label) >= width: break
            self.put(3,x,label,self.attr(tone))
            x+=len(label)+3
        if width-x>=23:
            self.put(3,x,bar(s['solved'],n,16)+f" {100*s['solved']//max(n,1)}%",self.attr('32'))
        buttons = [('C','Continue'),('D','Daily revision'),('R','Random')]
        if width<51:
            buttons = [('C','Resume'),('D','Due'),('R','Random')]
        self.shortcuts(buttons,y=actions_y,limit=1)

    def quick_open(self,key):
        if key=='D':
            self.topic = None
            self.selected = 0
            self.query = ''
            self.revision = True
            self.recent = self.searching = False
            return None
        if key=='C':
            row = max(self.rows,key=lambda r:r.get('opened',''))
        else:
            row = random.choice(self.filtered() or self.rows)
        self.connection['picker_context'] = dict(topic=topic_name(row['lesson']))
        return row['lesson']['id']

    def draw(self,present=True):
        w=self.window; height,width=w.getmaxyx(); w.erase()
        # Leave a blank line between groups when the window has room.
        gap = int(height >= 24 and not self.loading)
        home = not self.loading and self.choosing_topic and not self.searching
        self.search_y = 4 + gap
        actions_y = self.search_y + 1 + gap
        box_y = actions_y + 1 + gap if home else self.search_y + 2
        first_y = box_y + 2
        self.page_size = max(1, (height - box_y - 5)//3)
        self.list_rows.clear()
        self.actions.clear()
        if height<14 or width<45:
            self.put(0,0,'Enlarge to 45 x 14. Esc closes the picker.')
            w.refresh(); return
        library = self.rows[0]['lesson'].get('packTitle','LeetCode') if self.rows else 'Loop'
        self.put(0,2,'∞ LOOP',self.attr('1;35'))
        self.put(0,8,'  /  '+safe_text(library),curses.A_BOLD)
        controls = [('↑↓','Choose'),('Enter','Open'),('Esc','Back')]
        if not self.loading:
            controls += [('+','Load JSON'), ('Tab','Browse' if self.recent else 'Recent')]
        if not self.loading and not self.choosing_topic and width >= 80:
            controls.append(('←','Topics'))
        if width>=93:
            controls.append(('?', 'Keys'))
        self.shortcuts(controls, limit=2)
        if self.loading:
            self.put(3,2,'LOAD JSON  /  '+str(self.connection.get('pack_folder', PACKS)),curses.A_BOLD)
            self.put(4,2,safe_text(self.error) if self.error else 'Add a .json file here and reopen this list to refresh.', self.attr('1;31' if self.error else '90'))
        else:
            title='RECENTLY COMPLETED' if self.recent else 'CHOOSE A TOPIC' if self.choosing_topic else self.topic if self.topic not in (None,'__all__') else 'ALL PROBLEMS'
            count = str(len(self.groups)-1)+' topics · '+str(len(self.rows))+' problems' if self.choosing_topic else str(len(self.filtered()))+' problems'
            if home:
                self.dashboard(width,actions_y)
            else:
                if self.revision: title='DAILY REVISION'
                self.put(3,2,title,curses.A_BOLD)
                self.put(3,2+len(title),'  /  '+count,self.attr('90'))
            self.put(self.search_y,2,' Search ' if self.searching else ' / Find ',self.attr('1;33') | curses.A_REVERSE)
            self.put(self.search_y,11,safe_text(self.query) or 'Name, BFS, heap, window, DP…',
                     self.attr('1;33' if self.query else '90'))
        split=width>=112
        right=width-39 if split else width-2
        self.box(box_y,1,height-box_y-3,right,'LESSON PACKS' if self.loading else f'TOPICS · {len(self.groups)-1}' if self.choosing_topic else 'YOUR PROBLEMS')
        matches=self.entries()
        self.selected=max(0,min(self.selected,len(matches)-1))
        capacity=self.page_size
        start=max(0,self.selected-capacity+1)
        if not matches: self.put(first_y,3,'No reviews due today. Press Esc to return.' if self.revision and not self.query else 'No JSON packs found.' if self.loading else 'No completed problems yet.' if self.recent and not self.query else 'No matching problems. Clear your search.')
        for i,row in enumerate(matches[start:start+capacity],start):
            y=first_y+(i-start)*3; selected=i==self.selected
            attr=self.attr('1;36') | curses.A_REVERSE if selected else curses.A_BOLD
            self.list_rows[y] = self.list_rows[y+1] = i
            title=row['title'] if self.loading or self.choosing_topic else row['lesson']['title']
            self.put(y,3,(('› ' if selected else '  ')+title)[:right-5].ljust(right-5),attr)
            detail=row['detail'] if self.loading or self.choosing_topic else row['lesson']['difficulty'].title()+' · '+row['lesson']['pattern']+' · '+row['status']
            if 'done' in row and right>=57:
                self.put(y+1,5,bar(row['done'],row['total'],12),self.attr('32' if row['done'] else '90'))
                self.put(y+1,19,detail[:right-22],self.attr('90'))
            elif row.get('at') and len(detail)<=right-8:
                status = row['status']
                self.put(y+1,5,detail[:-len(status)],self.attr('90'))
                self.put(y+1,5+len(detail)-len(status),status,
                         self.attr('32' if status=='Passed tests' else '35'))
            else:
                self.put(y+1,5,detail[:right-8],self.attr('90'))
        if split:
            x=right+2
            self.box(box_y,x,height-box_y-3,width-x-1,'RECENT COMPLETIONS')
            for i,event in enumerate(self.events[:capacity]):
                y=first_y+i*3
                self.put(y,x+2,event['title'][:width-x-5],curses.A_BOLD)
                tested = event['kind']=='tested'
                label = 'Tested' if tested else 'Reviewed'
                self.put(y+1,x+2,label,self.attr('32' if tested else '35'))
                self.put(y+1,x+2+len(label),' · '+stamp(event['at']),self.attr('90'))
            if not self.events:
                self.put(first_y,x+2,'Your next completion goes here.')
                if first_y+2 < height-4:
                    self.put(first_y+2,x+2,'Run tests or type done.',curses.A_DIM)
        tip = 'Enter opens · Esc cancels search' if self.searching else 'j/k move · gg first · G last · / search · ? shortcuts'
        self.put(height-2,2,tip,self.attr('90'))
        if matches and matches[self.selected].get('warning'):
            self.put(height-1,2,matches[self.selected]['warning'],self.attr('31'))
        else:
            label=f'{self.selected+1}/{len(matches)}' if matches else '0 matches'
            self.put(height-1,2,label+' · Enter opens · Esc back',curses.A_DIM)
        w.move(4 if self.loading else self.search_y,min(width-2,11+len(self.query)))
        w.refresh()

    def run(self):
        while True:
            self.draw()
            key=self.window.get_wch()
            if key == curses.KEY_MOUSE:
                point = left_click()
                if not point: continue
                x, y = point
                action = self.actions.get(point)
                if action:
                    key = {'Enter':'\n','Esc':'\x1b','Tab':'\t','←':curses.KEY_LEFT}.get(action,action)
                elif y==self.search_y and not self.loading:
                    self.searching=True
                    continue
                elif y in self.list_rows and 2 <= x < (self.window.getmaxyx()[1]-39 if self.window.getmaxyx()[1]>=112 else self.window.getmaxyx()[1]-2):
                    self.selected = self.list_rows[y]
                    key = '\n'
                else: continue
            if not self.searching:
                if self.pending_g:
                    self.pending_g=False
                    if key=='g':
                        key=curses.KEY_HOME
                    elif isinstance(key,str) and key.isprintable() and not self.loading:
                        self.query+='g'
                        self.searching=True
                if not self.searching:
                    if key=='g':
                        self.pending_g=True
                        continue
                    if key=='?':
                        self.shortcut_help()
                        continue
                    if key=='/' and not self.loading:
                        self.searching=True
                        continue
                    if key in ('C','D','R') and self.choosing_topic and not self.loading:
                        result=self.quick_open(key)
                        if result: return result
                        continue
                    key={'j':curses.KEY_DOWN,'k':curses.KEY_UP,'G':curses.KEY_END}.get(key,key)
            if key == '+' and not self.loading and not self.searching:
                self.open_packs()
                continue
            if key in ('\x03','\x04'): return None
            if key == '\x1b':
                if self.searching:
                    self.searching=False
                    self.query=''
                    self.selected=0
                    continue
                if self.recent and not self.loading and not self.query: return None
                if self.back(): continue
                return None
            if key == curses.KEY_LEFT:
                self.searching=False
                if self.loading:
                    self.back()
                else:
                    self.query = ''
                    self.recent = False
                    self.back()
                continue
            if key in ('\n','\r',curses.KEY_ENTER):
                rows=self.entries()
                self.selected=max(0,min(self.selected,len(rows)-1))
                if rows:
                    if self.loading:
                        self.load_selected()
                    elif self.choosing_topic:
                        self.topic=rows[self.selected]['topic']; self.selected=0; self.searching=False
                    else:
                        self.connection['picker_context'] = dict(topic=self.topic, query=self.query, recent=self.recent, revision=self.revision)
                        return rows[self.selected]['lesson']['id']
            elif key==curses.KEY_UP: self.selected=max(0,self.selected-1)
            elif key==curses.KEY_DOWN: self.selected=min(max(0,len(self.entries())-1),self.selected+1)
            elif key in (curses.KEY_PPAGE,curses.KEY_NPAGE):
                page=self.page_size
                self.selected=max(0,min(len(self.entries())-1,self.selected+(-page if key==curses.KEY_PPAGE else page)))
            elif key==curses.KEY_HOME: self.selected=0
            elif key==curses.KEY_END: self.selected=max(0,len(self.entries())-1)
            elif self.loading: continue
            elif key=='\t': self.recent=not self.recent; self.revision=self.searching=False; self.selected=0; self.query=''
            elif key in ('\x7f','\b',curses.KEY_BACKSPACE): self.query=self.query[:-1]; self.selected=0
            elif key=='\x15': self.query=''; self.selected=0
            elif isinstance(key,str) and key.isprintable() and len(self.query)<100: self.query+=key; self.selected=0; self.searching=True


def print_picker(screen,rows,events,recent=False):
    screen.heading('Choose a problem · '+(rows[0]['lesson'].get('packTitle','LeetCode') if rows else 'Loop'))
    visible=recent_problems(rows,events) if recent else rows
    for i,row in enumerate(visible,1):
        l=row['lesson']; screen.paragraph(f"{i:2d}. **{l['title']}** · {l['difficulty']} · {l['pattern']} · {row['status']}")
        if row.get('warning'): screen.paragraph(row['warning'],'error')
    screen.heading('Recently completed')
    if not events: screen.paragraph('Nothing yet. Run your solution or mark a lesson reviewed with `done`.')
    for event in events[:5]:
        screen.paragraph(f"{event['title']} · {'Passed local tests' if event['kind']=='tested' else 'Reviewed'} · {stamp(event['at'])}")
    screen.paragraph('Enter a number or problem name; `recent` / `all` changes the list; `quit` exits.')
    return visible


def choose(home,lessons,screen,fullscreen=False,initial=None,recent=False,connection=None):
    rows,events=progress(home,lessons)
    if fullscreen:
        return fullscreen_window(lambda w:Picker(w,rows,events,screen.color,recent,initial,connection).run())
    while True:
        visible=print_picker(screen,rows,events,recent)
        value=input('\n  Choose › ').strip().lower()
        if value in ('quit','q','exit',''): return None
        if value in ('recent','all'): recent=value=='recent'; continue
        if value.isdigit() and 1<=int(value)<=len(visible): return visible[int(value)-1]['lesson']['id']
        matches=[r for r in visible if value==r['lesson']['id'] or value in r['lesson']['title'].lower()]
        if len(matches)==1: return matches[0]['lesson']['id']
        screen.paragraph('Choose a listed number or a more specific name.')
