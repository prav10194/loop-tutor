"""Run the exact LeetCode submission against examples and edge cases."""
from collections import deque
from collections import Counter
from copy import deepcopy
from itertools import product
import math
import contextlib
import io
import reprlib
from typing import List, Optional


def display_value(value):
    formatter = reprlib.Repr()
    formatter.maxlist = formatter.maxtuple = 30
    formatter.maxstring = 500
    formatter.maxother = 500
    return formatter.repr(value)[:2500]


class CaseFailure(AssertionError):
    def __init__(self, case, lesson, checks, actual=None, error=None):
        self.checks = checks
        self.failure = {
            'case': case['name'],
            'input': '\n'.join(f'{name} = {display_value(value)}' for name, value in zip(lesson['params'], case['args'])),
            'expected': display_value(case['expected']),
            'kind': 'runtime' if error is not None else 'wrong-answer',
        }
        if error is not None:
            message = f'{type(error).__name__}: {str(error)[:1000]}'
        else:
            self.failure['actual'] = display_value(actual)
            message = 'The returned value does not match the expected result.'
            kind=lesson.get('resultKind')
            if kind=='permutation':
                message='Return each integer from 0 through len(s) once, satisfying every I/D comparison.'
                self.failure['expectedLabel']='One valid output'
            elif kind=='max-subsequence':
                message='Return k values in their original relative order with the maximum possible sum.'
                self.failure['expectedLabel']='One valid output'
            elif kind in ('unordered','unordered-groups'):
                self.failure['expectedLabel']='Expected (outer order may vary)'
            elif kind=='in-place':
                message='Modify nums1 in place and return None; returning a new list does not satisfy this problem.'
            elif kind=='prefix':
                message='Return the kept length and store the correct values in nums[:length]. The remaining tail is ignored.'
        super().__init__(message)


class TreeNode:
    def __init__(self,val=0,left=None,right=None):
        self.val,self.left,self.right=val,left,right


def tree(values):
    if not values: return None
    root=TreeNode(values[0]); queue=deque([root]); index=1
    while queue and index<len(values):
        node=queue.popleft()
        for side in ('left','right'):
            if index>=len(values): break
            value=values[index]; index+=1
            if value is not None:
                child=TreeNode(value); setattr(node,side,child); queue.append(child)
    return root


def tree_values(root):
    queue=deque([root]); values=[]; seen=set()
    while queue:
        node=queue.popleft()
        if node is None: values.append(None); continue
        if id(node) in seen: raise AssertionError('Returned tree contains a cycle or shared child.')
        seen.add(id(node))
        values.append(node.val); queue.extend([node.left,node.right])
    while values and values[-1] is None: values.pop()
    return values


def fill_expected(image,sr,sc,color):
    board=deepcopy(image); old=board[sr][sc]; seen={(sr,sc)}; queue=deque([(sr,sc)])
    while queue:
        r,c=queue.popleft(); board[r][c]=color
        for nr,nc in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
            if 0<=nr<len(board) and 0<=nc<len(board[0]) and (nr,nc) not in seen and image[nr][nc]==old:
                seen.add((nr,nc)); queue.append((nr,nc))
    return board


def all_cases(lesson):
    yield from lesson['tests']
    if lesson.get('packId'): return
    if lesson['id']=='rotting-oranges':
        from checks import tiny_grids, expected_minutes
        for i,grid in enumerate(tiny_grids()):
            yield {'name':f'2x3 grid {i+1}','args':[grid],'expected':expected_minutes(grid)}
    elif lesson['id']=='flood-fill':
        for values in product(range(2),repeat=6):
            grid=[list(values[:3]),list(values[3:])]
            for r in range(2):
                for c in range(3):
                    for color in range(3):
                        yield {'name':f'fill {grid} from ({r},{c}) with {color}', 'args':[grid,r,c,color], 'expected':fill_expected(grid,r,c,color)}


def equivalent(actual,expected):
    if isinstance(expected,dict):
        return isinstance(actual,dict) and actual.keys()==expected.keys() and all(equivalent(actual[k],v) for k,v in expected.items())
    if isinstance(expected,list):
        return isinstance(actual,list) and len(actual)==len(expected) and all(equivalent(a,e) for a,e in zip(actual,expected))
    if isinstance(expected,bool): return actual is expected
    if isinstance(expected,float): return isinstance(actual,(float,int)) and math.isclose(actual,expected,rel_tol=1e-5,abs_tol=1e-5)
    if isinstance(expected,int): return type(actual) in (int,float) and actual==expected
    return actual==expected


def valid_result(lesson, case, actual):
    kind=lesson.get('resultKind','value')
    if kind=='permutation':
        pattern=case['args'][0]
        return (isinstance(actual,list) and all(type(x) is int for x in actual)
                and sorted(actual)==list(range(len(pattern)+1))
                and all((a<b if ch=='I' else a>b) for a,b,ch in zip(actual,actual[1:],pattern)))
    if kind=='max-subsequence':
        nums,k=case['args']
        if not isinstance(actual,list) or len(actual)!=k or any(type(x) is not int for x in actual): return False
        if sum(actual)!=sum(case['expected']): return False
        it=iter(nums)
        return all(any(x==v for x in it) for v in actual)
    if kind in ('unordered','unordered-groups'):
        if not isinstance(actual,list): return False
        def freeze(value):
            if isinstance(value,list): return ('list',tuple(freeze(v) for v in value))
            return (type(value).__name__,repr(value))
        return Counter(freeze(x) for x in actual)==Counter(freeze(x) for x in case['expected'])
    return equivalent(actual,case['expected'])


class LimitedOutput(io.StringIO):
    def write(self, value):
        remaining = 2000 - self.tell()
        if remaining > 0: super().write(value[:remaining])
        return len(value)


def check_solution(lesson,code,details=None):
    namespace={'__name__':'learner_solution','TreeNode':TreeNode,'List':List,'Optional':Optional}
    # Only judge-provided types are supplied. Imports and returns must be in the draft.
    exec(compile(code,'solution.py','exec'),namespace)
    if 'Solution' not in namespace: raise AssertionError('Define class Solution with the LeetCode method.')
    checks=0
    for case in all_cases(lesson):
        args=deepcopy(case['args'])
        for index in lesson.get('treeArgs',[]): args[index]=tree(args[index])
        output=LimitedOutput()
        try:
            with contextlib.redirect_stdout(output):
                actual=getattr(namespace['Solution'](),lesson['method'])(*args)
            if lesson.get('resultKind')=='tree': actual=tree_values(actual)
            elif lesson.get('resultKind')=='in-place': actual={'return':actual,'nums':args[0]}
            elif lesson.get('resultKind')=='prefix':
                actual={'length':actual,'prefix':args[0][:actual] if type(actual) is int and 0<=actual<=len(args[0]) else []}
        except Exception as error:
            failure=CaseFailure(case, lesson, checks, error=error)
            failure.failure['printed']=output.getvalue()
            raise failure from error
        if not valid_result(lesson,case,actual):
            failure=CaseFailure(case, lesson, checks, actual=actual)
            failure.failure['printed']=output.getvalue()
            raise failure
        if details is not None and len(details)<12:
            details.append({'name':case['name'], 'input': '\n'.join(f'{name} = {display_value(value)}' for name,value in zip(lesson['params'],case['args'])), 'expected':display_value(case['expected']), 'actual':display_value(actual), 'printed':output.getvalue()})
        checks+=1
    return checks
