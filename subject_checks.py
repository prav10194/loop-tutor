"""Run read-only SQLite exercises against fresh fixtures in the check worker."""
from contextlib import closing
import sqlite3
from catalog_checks import CaseFailure, equivalent


def check_query(lesson, query):
    for index,case in enumerate(lesson['tests']):
        with closing(sqlite3.connect(':memory:')) as db:
            for name,columns in lesson['tables'].items():
                db.execute(f'CREATE TABLE "{name}" ('+', '.join(f'"{c}"' for c in columns)+')')
                db.executemany(f'INSERT INTO "{name}" VALUES ('+', '.join('?' for _ in columns)+')',
                               case['args'][0][name])
            db.execute('PRAGMA query_only=ON')
            allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                       getattr(sqlite3,'SQLITE_RECURSIVE',33)}
            db.set_authorizer(lambda action,*_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
            try:
                cursor=db.execute(query)
                if cursor.description is None:
                    raise ValueError('Write one SELECT query.')
                actual=[list(row) for row in cursor.fetchmany(len(case['expected'])+1)]
            except (sqlite3.Error, ValueError) as error:
                raise CaseFailure(case,lesson,index,error=error) from error
            if not equivalent(actual,case['expected']):
                raise CaseFailure(case,lesson,index,actual=actual)
    return len(lesson['tests'])
