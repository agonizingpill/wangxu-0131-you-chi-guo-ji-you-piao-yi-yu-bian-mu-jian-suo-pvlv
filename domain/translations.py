"""仅接受同发行且双方词条修订仍一致的异语桥接。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('left_name', 'right_name', 'decision', 'witness', 'left_seen', 'right_seen')
TABLE = 'translations'


def values_for(conn, body):
    values = {
        'left_name': read(body, 'left_name', 'code'),
        'right_name': read(body, 'right_name', 'code'),
        'decision': read(body, 'decision', 'choice:same:broad:rejected'),
        'witness': read(body, 'witness', 'text'),
        'left_seen': read(body, 'left_seen', 'int:1:1000000'),
        'right_seen': read(body, 'right_seen', 'int:1:1000000'),
    }
    require(conn, 'philatelic_names', values['left_name'], live=True)
    require(conn, 'philatelic_names', values['right_name'], live=True)
    left = require(conn, 'philatelic_names', values['left_name'])
    right = require(conn, 'philatelic_names', values['right_name'])
    if left['locale'] == right['locale']:
        raise BusinessError('A language bridge spans distinct locales')
    if left['issue'] != right['issue'] and values['decision'] == 'same':
        raise BusinessError('Terms belong to distinct issues')
    if (values['left_seen'], values['right_seen']) != (left['revision'], right['revision']):
        raise BusinessError('Bridge requires current revisions', code='stale_bridge')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM translations_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO translations_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO translations(code, left_name, right_name, decision, witness, left_seen, right_seen) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE translations SET left_name=?, right_name=?, decision=?, witness=?, left_seen=?, right_seen=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE translations SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM translations WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'left_name': 'code', 'right_name': 'code', 'decision': 'choice:same:broad:rejected', 'witness': 'text', 'left_seen': 'int:1:1000000', 'right_seen': 'int:1:1000000'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    # A withdrawn bridge is stale evidence, not a missing reference: callers such
    # as the catalog lookup must be able to skip it and fall back to an older
    # edition whose certificate is still valid.
    bridge = require(conn, TABLE, read(body, 'code', 'code'))
    left = require(conn, 'philatelic_names', bridge['left_name'])
    right = require(conn, 'philatelic_names', bridge['right_name'])
    issue = require(conn, 'postage_issues', left['issue'])
    stale = bridge['withdrawn'] or left['withdrawn'] or right['withdrawn'] or issue['withdrawn'] or (
        left['revision'], right['revision']) != (bridge['left_seen'], bridge['right_seen'])
    valid = not stale and bridge['decision'] == 'same' and left['issue'] == right['issue']
    return {'status': 'aligned' if valid else 'stale_bridge' if stale else 'not_equivalent',
            'bridge_revision': bridge['revision'], 'issue': left['issue'] if valid else None,
            'locales': [left['locale'], right['locale']], 'witness': bridge['witness'] if valid else None}
