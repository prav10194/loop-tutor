"""Portable lesson packs. Parsing a pack never runs its Python code."""
import ast
import hashlib
import json
from pathlib import Path
import re

from catalog import problem_section

PACKS = Path(__file__).resolve().parent / 'packs'
DEMO = PACKS / 'trail.json'
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


def discover(folder=PACKS):
    return sorted((p for p in Path(folder).glob('*.json') if p.is_file()),
                  key=lambda p: p.name.casefold())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(obj, key):
    value = obj.get(key)
    require(isinstance(value, str) and value.strip(), f'Missing or empty {key}')
    return value


def slug(obj):
    value = text(obj, 'id')
    require(len(value) <= 100 and SLUG.fullmatch(value), 'Use lowercase words and hyphens for id')
    return value


def load_pack(path):
    path = Path(path).expanduser()
    try:
        require(path.stat().st_size <= 8_000_000, 'Pack exceeds 8 MB')
        data = json.loads(path.read_text(encoding='utf-8'))
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        require(isinstance(data, dict) and type(data.get('version')) is int and data['version'] == 1, 'Expected a version 1 lesson pack')
        pack_id = slug(data)
        title = text(data, 'title')
        items = data.get('lessons')
        require(isinstance(items, list) and items, 'Add at least one lesson')
        lessons, seen = [], set()
        for number, item in enumerate(items, 1):
            try:
                require(isinstance(item, dict), 'Expected a lesson object')
                lesson = build_lesson(item, pack_id, title)
                require(lesson['id'] not in seen, 'Duplicate lesson id')
                seen.add(lesson['id'])
                lessons.append(lesson)
            except (ValueError, SyntaxError, TypeError, AttributeError, KeyError) as error:
                raise ValueError(f'Lesson {number} — {error}') from error
        return lessons
    except (ValueError, OSError, RecursionError) as error:
        raise ValueError(f'{path.name} — {error}') from error


def build_lesson(item, pack_id, pack_title):
    identifier = slug(item)
    title, problem, topic = (text(item, k) for k in ('title', 'problem', 'topic'))
    require(topic != '__all__', 'Choose a topic name other than __all__')
    code = text(item, 'code').rstrip()+'\n'
    require(len(code.encode()) <= 64000, 'Solution exceeds 64 KB')
    language = item.get('language','python')
    require(language in ('python','sql','notes'), 'Choose python, sql or notes')
    if language == 'python':
        tree = ast.parse(code)
        compile(tree, '<lesson>', 'exec')
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Solution']
        require(len(classes) == 1, 'Define one Solution class')
        methods = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and not n.name.startswith('_')]
        require(len(methods) == 1, 'Define one public method, prefix helpers with _')
        method = methods[0]
        args = method.args
        require(args.args and args.args[0].arg == 'self' and not (args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs or method.decorator_list),
                'Use a regular instance method with positional arguments')
        params = [a.arg for a in args.args[1:]]
        # Do not copy executable imports, annotations or defaults into a new draft.
        starter = 'class Solution:\n    def '+method.name+'('+', '.join(['self']+params)+'):\n'
        method_name = method.name
    elif language == 'sql':
        tables = item.get('tables')
        require(isinstance(tables,dict) and tables, 'Provide table names and column lists')
        for name, columns in tables.items():
            require(isinstance(columns,list) and columns and all(isinstance(k,str) and
                    re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',k) for k in [name]+columns)
                    and len(set(c.lower() for c in columns))==len(columns),'Invalid SQL table or column names')
        params, method_name, starter = ['tables'], 'query', 'SELECT '
    else:
        params, method_name, starter = [], 'notes', ''
    tests = item.get('tests') if language!='notes' else [
        dict(args=[],expected=text(item,'example'))]
    require(isinstance(tests, list) and tests, 'Include one or more tests')
    cases = []
    for i, case in enumerate(tests, 1):
        require(isinstance(case, dict) and isinstance(case.get('args'), list) and
                len(case['args']) == len(params) and 'expected' in case, f'Check args and expected for test {i}')
        if language=='sql':
            fixture = case['args'][0]
            require(isinstance(fixture,dict) and fixture.keys()==tables.keys(), 'Supply rows for every table')
            for name, rows in fixture.items():
                require(isinstance(rows,list) and all(isinstance(row,list) and len(row)==len(tables[name])
                        and all(v is None or isinstance(v,(int,float,str)) for v in row) for row in rows),
                        'Check SQL fixture column counts and values')
            require(isinstance(case['expected'],list) and all(isinstance(r,list) for r in case['expected']),
                    'Expected query results must be an array of rows')
        cases.append(dict(case, name=str(case.get('name', f'Example {i}'))))
    first = cases[0]
    inputs = ', '.join(f'{p} = {json.dumps(v)}' for p,v in zip(params, first['args']))
    example = f"**Input:** {inputs}\n**Output:** {json.dumps(first['expected'])}"
    if language=='notes':
        example=item['example']
    if language=='sql':
        schema = ', '.join(name+'('+', '.join(cols)+')' for name,cols in tables.items())
        problem += '\n\nTables · '+schema
    lines = code.splitlines()
    blocks = item.get('sections')
    require(isinstance(blocks, list) and blocks, 'Add at least one teaching section')
    require(all(isinstance(b, dict) for b in blocks), 'Sections must be objects')
    starts = [b['start'] for b in blocks]
    require(all(type(n) is int for n in starts) and starts == sorted(set(starts))
            and starts[0] == 1 and starts[-1] <= len(lines), 'Section starts must increase from line 1')
    sections = []
    for i, (block, start, end) in enumerate(zip(blocks, starts, starts[1:]+[len(lines)+1])):
        note = text(block, 'explanation')
        sections.append(dict(id=f'step-{i+1}', title=text(block,'title'), explanation=note,
                             reference='\n'.join(lines[start-1:end-1]), lineStart=start,
                             task='Write this part of the method.', hint=note, starter=starter, diagram=''))
    visuals = item.get('walkthrough', [])
    require(isinstance(visuals, list), 'walkthrough must be a list')
    frames = []
    for frame in visuals:
        require(isinstance(frame, dict), 'Each walkthrough frame must be an object')
        span = frame.get('lines', [1, len(lines)])
        require(isinstance(span, list) and len(span) == 2, 'Frame lines must be [first, last]')
        start, end = span
        require(type(start) is int and type(end) is int and 1 <= start <= end <= len(lines),
                'Frame lines must point into the solution')
        frames.append(dict(title=text(frame,'title'), diagram=text(frame,'diagram'),
                           lineStart=start, lineEnd=end, code='\n'.join(lines[start-1:end])))
    if not frames and language=='notes':
        frames = [dict(title='Scenario',diagram=example)]
    if not frames:
        frames = [dict(title=case['name'], diagram=json.dumps(case['args'])+' → '+json.dumps(case['expected']))
                  for case in cases]
    diagram = '\n\n'.join(f["title"]+'\n'+f['diagram'] for f in frames)
    sections.append(dict(id='walkthrough', title='Example walkthrough', kind='walkthrough',
                         explanation='Step through the example.', hint=sections[-1]['hint'],
                         task='Follow the example.', reference='', diagram=diagram))
    lesson = dict(format='leetcode', id=identifier, packId=pack_id, packTitle=pack_title,
                  title=title, problem=problem, topic=topic, pattern=str(item.get('pattern', topic)),
                  difficulty=str(item.get('difficulty', 'Practice')), method=method_name, params=params, language=language,
                  starter=starter, reference=code, sections=sections, walkthrough=frames,
                  sourceNote='From '+pack_title+'.', tests=cases, example=example,
                  timeComplexity=str(item.get('timeComplexity','unspecified')),
                  spaceComplexity=str(item.get('spaceComplexity','unspecified')),
                  navigationVersion=2, version=hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:16])
    if language=='sql':
        lesson['tables']=tables
    intro = problem_section(lesson)
    if language=='notes':
        intro.update(contract='Write your own explanation. Compare it with the reference and mark it reviewed with done.',
                     task='Use w to write notes, then Fn + F9 to compare.')
    elif language=='sql':
        intro['contract']='Write a single SQLite SELECT query. Return the rows in the requested order.'
    if len(cases) == 1:
        intro['extraExample'] = ''
    lesson['sections'] = [intro] + sections
    return lesson
