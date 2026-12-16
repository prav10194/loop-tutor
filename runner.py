"""Execute learner code in a bounded child process, never in the tutor process.

This is a local developer runner, not a security sandbox for untrusted code.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import traceback


def run_checks(lesson, drafts, section, complete=False, timeout=5):
    if lesson.get('language')=='notes':
        return {'passed':False,'checks':0,'message':'Self-review lesson. Compare your notes with Fn + F9 and type done after reviewing.'}
    if lesson.get('language')=='sql' and drafts[0].strip() in ('','SELECT'):
        return {'passed':False,'checks':0,'message':'Finish the SELECT query before running it.'}
    if lesson.get('format') == 'leetcode' and drafts[0].strip() == lesson['starter'].strip():
        return {'passed':False, 'checks':0, 'message':'The method is empty. Write a solution before running it.'}
    with tempfile.TemporaryDirectory(prefix='loop-check-') as folder:
        work = Path(folder)
        request = work/'request.json'
        result = work/'result.json'
        request.write_text(json.dumps({'lesson':lesson, 'drafts':drafts, 'section':section, 'complete':complete}))
        # The child must not inherit API keys or other credentials from this shell.
        environment = {'PATH':os.defpath, 'HOME':str(work), 'TMPDIR':str(work), 'LANG':'en_US.UTF-8'}
        with (work/'output.txt').open('wb') as output:
            process = subprocess.Popen([sys.executable, '-I', str(Path(__file__).resolve()), str(request), str(result)],
                                       cwd=work, env=environment, stdout=output, stderr=output,
                                       start_new_session=True)
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                return {'passed':False, 'checks':0, 'message':'Stopped after 5 seconds. Check for a loop that never ends.'}
            except BaseException:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
        if result.exists():
            try:
                payload = json.loads(result.read_text())
                if isinstance(payload.get('passed'), bool) and isinstance(payload.get('checks'), int):
                    return payload
            except (ValueError, OSError):
                pass
        return {'passed':False, 'checks':0, 'message':'The check process stopped unexpectedly. Look for an infinite loop, excessive output, or a process exit in your code.'}


def worker(request_path, result_path):
    # Apply limits before any learner code is loaded. File output is bounded too.
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (3,3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (256_000,256_000))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from checks import cases, verify, tiny_grids
    payload = json.loads(Path(request_path).read_text())
    lesson, drafts, section = payload['lesson'], payload['drafts'], payload['section']
    complete = payload['complete']
    references = [s['reference'] for s in lesson['sections']]
    code = 'from collections import deque\n\n'
    if lesson.get('format') == 'leetcode':
        code = drafts[0]
    elif complete:
        code += '\n\n'.join(drafts)
    else:
        code += '\n\n'.join(references[:section] + [drafts[section]])
    checks = 0
    try:
        if lesson.get('language')=='sql':
            from subject_checks import check_query
            checks = check_query(lesson,code)
        elif lesson.get('format') == 'leetcode':
            from catalog_checks import check_solution
            details=[]
            checks = check_solution(lesson, drafts[0], details)
        else:
            namespace = {'__name__':'learner_solution'}
            exec(compile(code, 'solution.py', 'exec'), namespace)
            sections = range(4) if complete else [section]
            for index in sections:
                for name, data in cases(index):
                    try:
                        verify(namespace,index,data)
                    except AssertionError as error:
                        raise AssertionError(f'{name}: {error}') from error
                    checks += 1
            if complete or section == 3:
                for grid in tiny_grids():
                    verify(namespace,3,grid)
                    checks += 1
        result = {'passed':True,'checks':checks,'message':f'{checks} checks passed.'}
        if lesson.get('language','python')=='python' and lesson.get('format')=='leetcode': result['cases']=details
    except BaseException as error:
        if isinstance(error,SyntaxError):
            detail = f'SyntaxError at solution.py line {error.lineno}: {error.msg}'
        elif hasattr(error, 'failure'):
            detail = str(error)[:1400]
        elif isinstance(error,NotImplementedError):
            detail = 'This section is still a starter. Use write or edit to fill it in, or use to try the reference.'
        else:
            detail = f'{type(error).__name__}: {str(error)[:1400]}'
        result = {'passed':False,'checks':getattr(error, 'checks', checks),'message':detail}
        failure = dict(getattr(error, 'failure', {}))
        cause = error.__cause__ or error
        line = error.lineno if isinstance(error, SyntaxError) else None
        for frame in traceback.extract_tb(cause.__traceback__):
            if frame.filename == 'solution.py': line = frame.lineno
        if line:
            failure['line'] = line
            source = code.splitlines()
            if 0 < line <= len(source): failure['source'] = source[line-1]
        if lesson.get('format')=='leetcode' and 'details' in locals(): result['cases']=details
        if failure: result['failure'] = failure
        if (isinstance(cause, ModuleNotFoundError) and cause.name in ('deque', 'dequeue')) or (isinstance(cause, NameError) and "'dequeue'" in str(cause)):
            result['hint'] = ('**Use deque, not dequeue.** It comes from Python’s collections module. '
                              'Replace the import with `from collections import deque`, '
                              'then create the queue with `queue = deque()`.')
    Path(result_path).write_text(json.dumps(result))


if __name__ == '__main__':
    worker(sys.argv[1],sys.argv[2])
