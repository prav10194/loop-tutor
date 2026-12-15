"""Per-library progress from recorded local completions."""
from collections import defaultdict
from datetime import date, datetime, timedelta


def summary(rows, events, today=None):
    today = today or date.today()
    days = defaultdict(set)
    solved, reviewed = set(), set()
    for event in events:
        try:
            day = datetime.fromisoformat(event['at']).astimezone().date()
        except (ValueError, OverflowError, OSError):
            continue
        if day > today:
            continue
        key = event['id']
        days[key].add(day)
        (solved if event['kind']=='tested' else reviewed).add(key)
    active = set().union(*days.values())
    cursor = today if today in active else today-timedelta(days=1)
    streak = 0
    while cursor in active:
        streak += 1
        cursor -= timedelta(days=1)
    due = []
    intervals = (1,3,7,14,30)
    for row in rows:
        history = sorted(days.get(row['lesson']['id'], ()))
        if not history: continue
        level = 0
        last = history[0]
        for day in history[1:]:
            if (day-last).days >= intervals[level]:
                level = min(level+1,len(intervals)-1)
            last = day
        due_day = last+timedelta(days=intervals[level])
        if due_day <= today:
            due.append((due_day,row))
    return dict(solved=len(solved), reviewed=len(reviewed-solved), streak=streak,
                due=[row for _,row in sorted(due,key=lambda pair:pair[0])])


def bar(count, total, width):
    size = round(width*count/max(1,total))
    return '━'*size+'┄'*(width-size)
