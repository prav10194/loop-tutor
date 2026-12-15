"""Build terminal lessons from canonical solutions plus authored teaching notes."""
import ast
import hashlib
import json
from pathlib import Path


def anchor_index(lines, anchor, title):
    text = anchor['text'] if isinstance(anchor, dict) else anchor
    matches = [i for i, line in enumerate(lines) if line.startswith(text)]
    if isinstance(anchor, dict):
        occurrence = anchor.get('occurrence', 0)
        if len(matches) != anchor.get('matches') or not 1 <= occurrence <= len(matches):
            raise ValueError(f'Update repeated code anchor for {title}: {anchor}')
        return matches[occurrence-1]
    if len(matches) != 1:
        raise ValueError(f'Update code anchor for {title}: {anchor}')
    return matches[0]


def focused_code(lines, focus, title):
    positions = [anchor_index(lines, focus[key], title) for key in ('start', 'end')]
    start, end = positions
    if end < start:
        raise ValueError(f'Walkthrough code anchors are reversed for {title}')
    return {'code': '\n'.join(lines[start:end+1]), 'lineStart': start+1, 'lineEnd': end+1}


def problem_section(lesson):
    """A reading-first introduction using the same canonical examples and contract."""
    case = next((t for t in reversed(lesson['tests'])
                 if t['args'] != lesson['tests'][0]['args']), lesson['tests'][0])
    value = lambda v: json.dumps(v, ensure_ascii=False)
    inputs = ', '.join(f'{name} = {value(arg)}' for name, arg in zip(lesson['params'], case['args']))
    expected = case['expected']
    kind = lesson.get('resultKind')
    if kind == 'in-place':
        output = f"{lesson['params'][0]} becomes {value(expected['nums'])}; return None."
        contract = 'Change the input array in place. Return None; do not return a new array.'
    elif kind == 'prefix':
        output = f"Return {expected['length']}; the kept prefix is {value(expected['prefix'])}."
        contract = 'Return the number of kept values and put those values at the start of the input array.'
    else:
        output = value(expected)
        contract = 'Return the requested result from your method; printing it is not the answer.'
        if kind in ('permutation', 'max-subsequence'):
            output += ' (one valid answer)'
        elif kind in ('unordered', 'unordered-groups'):
            output += ' (outer order may vary)'
    tree_note = ' Trees in these examples use level-order lists; null means a missing child.' if lesson.get('treeArgs') or kind == 'tree' else ''
    return {
        'id': 'problem', 'kind': 'problem', 'title': 'Problem & examples',
        'explanation': lesson['problem'], 'reference': '', 'diagram': '',
        'example': lesson['example'],
        'extraExample': f'**Input:** {inputs}\n\n**Output:** {output}',
        'contract': f"Implement Solution.{lesson['method']}({', '.join(lesson['params'])}). {contract}{tree_note}",
        'hint': lesson['problem']+'\n\n'+lesson['example'],
        'task': 'Type `next` for the first solution step, or `write` to start your draft. In the editor, Fn + F7 and Fn + F8 move through the lesson.',
        'starter': lesson['starter'],
    }


def load_catalog(root):
    root = Path(root)
    cards = {c['id']: c for c in json.loads((root/'shared/content/coding/cards.json').read_text())}
    spec = json.loads((root/'shared/content/practice/catalog.json').read_text())
    lessons = []
    for item in spec['lessons']:
        card = cards[item['sourceCardId']]
        if card.get('isSupplementary'):
            raise ValueError('Guided lessons must reference a primary problem card')
        for key in ('pattern', 'params', 'sections', 'walkthrough', 'tests'):
            if not item.get(key): raise ValueError(f'{card["title"]} is missing {key}')
        code = card['code'].rstrip()+'\n'
        tree = ast.parse(code)
        classes = [n for n in tree.body if isinstance(n,ast.ClassDef) and n.name == 'Solution']
        if len(classes) != 1: raise ValueError(f'{card["title"]} must have exactly one Solution class')
        cls = classes[0]
        method = next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name == item['method'])
        assert [a.arg for a in method.args.args] == ['self']+item['params'], 'Signature differs from lesson'
        imports = [ast.get_source_segment(code,n) for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))]
        starter = ('\n'.join(imports)+'\n\n' if imports else '') + 'class Solution:\n    def '+item['method']+'(self, '+', '.join(item['params'])+'):\n        raise NotImplementedError("Write your solution here")\n'
        lines = code.splitlines()
        frames = [{**frame, **focused_code(lines, frame['codeFocus'], card['title'])}
                  for frame in item['walkthrough']]
        starts = []
        for section in item['sections']:
            starts.append(anchor_index(lines,section['start'],card['title']))
        if starts != sorted(set(starts)):
            raise ValueError('Lesson code blocks must follow solution order')
        sections = []
        walkthrough = '\n\n'.join(f"{i+1}. {frame['title']}\n{frame['diagram']}" for i,frame in enumerate(item['walkthrough']))
        for i, section in enumerate(item['sections']):
            end = starts[i+1] if i+1 < len(starts) else len(lines)
            sections.append({**section,'reference':'\n'.join(lines[starts[i]:end]).rstrip(),
                'lineStart':starts[i]+1,
                'task':'Type `write` to work on your one complete Solution class. This step focuses on the block above. `check` tests the whole draft; finish all blocks before expecting it to pass.',
                'hint':section['explanation'],'diagram':walkthrough,'starter':starter})
        sections.append({'id':'walkthrough','title':'Example walkthrough','kind':'walkthrough',
                         'explanation':'Follow the same example one state at a time. `next` / `previous` moves through the frames; `complete` jumps to the full code.',
                         'reference':'','task':'Type `write` to practice the full solution, or ask a question about this example.',
                         'hint':item['sections'][min(1,len(item['sections'])-1)]['explanation'],'diagram':walkthrough})
        slug = card['relatedURL'].rstrip('/').split('/')[-1]
        lesson = {**item,'format':'leetcode','id':slug,'sourceCardId':card['id'],
                  'title':card['title'],'difficulty':card['difficulty'],'problem':card['shortText'],
                  'example':card.get('example',''),'reference':code,'starter':starter,'sections':sections,
                  'walkthrough':frames,
                  'relatedURL':card['relatedURL'],'timeComplexity':card.get('timeComplexity',''),
                  'spaceComplexity':card.get('spaceComplexity','')}
        lesson['version'] = hashlib.sha256(json.dumps(lesson,sort_keys=True).encode()).hexdigest()[:16]
        # This presentation-only insertion must not invalidate existing code checks.
        # Sessions migrate old section indices once using navigationVersion.
        # The old template above is part of the persisted version hash only.
        lesson['starter'] = starter.rsplit('        raise ', 1)[0]
        for section in sections[:-1]:
            section['starter'] = lesson['starter']
        lesson['sections'] = [problem_section(lesson)] + sections
        lesson['navigationVersion'] = 2
        lesson['topic'] = card.get('topic', 'Other')
        lessons.append(lesson)
    return lessons
