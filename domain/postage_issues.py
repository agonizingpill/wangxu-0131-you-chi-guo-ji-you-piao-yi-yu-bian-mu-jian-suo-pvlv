"""按发行地及版印核查横纵齿孔，保留两轴残差。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('country', 'period', 'face_value', 'horizontal', 'vertical', 'printing', 'reference')
TABLE = 'postage_issues'


def values_for(conn, body):
    values = {
        'country': read(body, 'country', 'code'),
        'period': read(body, 'period', 'int:1800:2100'),
        'face_value': read(body, 'face_value', 'int:1:100000'),
        'horizontal': read(body, 'horizontal', 'real:5:25'),
        'vertical': read(body, 'vertical', 'real:5:25'),
        'printing': read(body, 'printing', 'choice:铜版:凹版:石印'),
        'reference': read(body, 'reference', 'text'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM postage_issues_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO postage_issues_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO postage_issues(code, country, period, face_value, horizontal, vertical, printing, reference) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE postage_issues SET country=?, period=?, face_value=?, horizontal=?, vertical=?, printing=?, reference=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE postage_issues SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM postage_issues WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'country': 'code', 'period': 'int:1800:2100', 'face_value': 'int:1:100000', 'horizontal': 'real:5:25', 'vertical': 'real:5:25', 'printing': 'choice:铜版:凹版:石印', 'reference': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    expect(body, ('country', 'h', 'v', 'tolerance'))
    country = read(body, 'country', 'code')
    h, v = (read(body, axis, 'real:5:25') for axis in ('h', 'v'))
    tolerance = read(body, 'tolerance', 'real:0.01:2', default=0.35)
    matches, reversed_codes = [], []
    for row in rows(conn, 'SELECT * FROM postage_issues WHERE country=? AND withdrawn=0', (country,)):
        direct = (abs(h - row['horizontal']), abs(v - row['vertical']))
        reversed_axes = (abs(v - row['horizontal']), abs(h - row['vertical']))
        if max(direct) <= tolerance:
            matches.append({'code': row['code'], 'issue_revision': row['revision'],
                            'residual': round(math.hypot(*direct), 4), 'printing': row['printing']})
        elif max(reversed_axes) <= tolerance:
            reversed_codes.append(row['code'])
    matches.sort(key=lambda item: (item['residual'], item['code']))
    return {'status': 'matched' if matches else 'axes_review' if reversed_codes else 'unmatched',
            'matches': matches, 'reversed_axes': sorted(reversed_codes)}
