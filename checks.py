"""Small behavioral checks for each BFS building block and the assembled solution."""
from collections import deque
from itertools import product


def expected_minutes(grid):
    """Independent synchronous simulation, deliberately not the taught BFS."""
    board = [row[:] for row in grid]
    minutes = 0
    while any(1 in row for row in board):
        changes = []
        for r, row in enumerate(board):
            for c, value in enumerate(row):
                if value != 1:
                    continue
                if any(0 <= nr < len(board) and 0 <= nc < len(row) and board[nr][nc] == 2
                       for nr, nc in ((r+1,c),(r-1,c),(r,c+1),(r,c-1))):
                    changes.append((r,c))
        if not changes:
            return -1
        for r,c in changes:
            board[r][c] = 2
        minutes += 1
    return minutes


def cases(section):
    if section == 0:
        return [
            ('one source', [[2,1,1],[1,1,0],[0,1,1]]),
            ('multiple sources', [[2,1,2],[1,0,1]]),
            ('no rotten oranges', [[1,1]]),
            ('no fresh oranges', [[0,2]]),
            ('single fresh cell', [[1]]),
        ]
    if section == 1:
        return [
            ('corner and boundaries', ([[2,1,1],[1,1,0]], (0,0))),
            ('all four directions', ([[1,1,1],[1,2,1],[1,1,1]], (1,1))),
            ('skip empty and rotten cells', ([[2,0],[2,1]], (0,0))),
            ('single cell', ([[2]], (0,0))),
            ('preserve existing queue entries', ([[2,1,2]], (0,0))),
        ]
    if section == 2:
        return [
            ('one layer only', [[2,1,1],[1,1,0],[0,1,1]]),
            ('shared neighbor is added once', [[2,1,2]]),
            ('a long row takes multiple minutes', [[2,1,1,1]]),
            ('nothing can spread', [[2,0,1]]),
        ]
    examples = [
        ('example takes four minutes', [[2,1,1],[1,1,0],[0,1,1]]),
        ('unreachable fresh orange', [[2,1,1],[0,1,1],[1,0,1]]),
        ('no fresh oranges', [[0,2]]),
        ('fresh but no source', [[1]]),
        ('multiple sources spread simultaneously', [[2,1,1,1,2]]),
        ('vertical spread', [[2],[1],[1]]),
        ('already rotten', [[2]]),
    ]
    return examples


def verify(namespace, section, value):
    if section == 0:
        grid = [r[:] for r in value]
        queue, fresh = namespace['collect_sources'](grid)
        expected = [(r,c) for r,row in enumerate(value) for c,v in enumerate(row) if v == 2]
        assert isinstance(queue, deque), 'Return a deque, so popleft() is efficient.'
        assert sorted(queue) == sorted(expected), f'Expected source positions {expected}; got {list(queue)}'
        count = sum(row.count(1) for row in value)
        assert fresh == count, f'Expected fresh count {count}; got {fresh}'
        assert grid == value, 'Collecting sources should not change the grid.'
    elif section == 1:
        original, (r,c) = value
        grid = [row[:] for row in original]
        queue = deque([(-9,-9)])
        neighbors = [(nr,nc) for nr,nc in ((r+1,c),(r-1,c),(r,c+1),(r,c-1))
                     if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]) and grid[nr][nc] == 1]
        changed = namespace['spread_neighbors'](grid,queue,r,c)
        expected = [row[:] for row in original]
        for nr,nc in neighbors:
            expected[nr][nc] = 2
        assert changed == len(neighbors), f'Expected {len(neighbors)} newly rotten; got {changed}'
        assert grid == expected, f'Expected grid {expected}; got {grid}'
        items = list(queue)
        assert items and items[0] == (-9,-9), 'Keep items already in the queue.'
        assert sorted(items[1:]) == sorted(neighbors), f'Append each fresh neighbor once: {neighbors}; got {items[1:]}'
    elif section == 2:
        grid = [row[:] for row in value]
        sources = [(r,c) for r,row in enumerate(grid) for c,v in enumerate(row) if v == 2]
        queue = deque(sources)
        expected = set()
        for r,c in sources:
            for nr,nc in ((r+1,c),(r-1,c),(r,c+1),(r,c-1)):
                if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]) and grid[nr][nc] == 1:
                    expected.add((nr,nc))
        changed = namespace['rot_one_minute'](grid,queue)
        assert changed == len(expected), f'One minute should rot {len(expected)} cells; got {changed}'
        assert len(queue) == len(expected) and set(queue) == expected, 'Leave just the next layer in the queue; do not process it yet.'
        expected_grid = [row[:] for row in value]
        for r,c in expected:
            expected_grid[r][c] = 2
        assert grid == expected_grid, 'Only immediate fresh neighbors should change this minute.'
    else:
        original = [row[:] for row in value]
        actual = namespace['oranges_rotting'](original)
        expected = expected_minutes(value)
        assert actual == expected, f'Grid {value}: expected {expected}, got {actual}'


def tiny_grids():
    # Exhaustively cover every 2x3 grid, including multiple sources and blocked cells.
    for values in product(range(3), repeat=6):
        yield [list(values[:3]), list(values[3:])]
