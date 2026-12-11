"""用可引用版次和异语桥接形成在线目录回报，撤页实时生效。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('bridge', 'publisher', 'serial', 'edition', 'page', 'bridge_seen', 'valid_from')
TABLE = 'numbering'


def values_for(conn, body):
    values = {
        'bridge': read(body, 'bridge', 'code'),
        'publisher': read(body, 'publisher', 'text'),
        'serial': read(body, 'serial', 'code'),
        'edition': read(body, 'edition', 'int:1:99'),
        'page': read(body, 'page', 'int:1:3000'),
        'bridge_seen': read(body, 'bridge_seen', 'int:1:1000000'),
        'valid_from': read(body, 'valid_from', 'int:19000101:21000101'),
    }
    require(conn, 'translations', values['bridge'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM numbering_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO numbering_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO numbering(code, bridge, publisher, serial, edition, page, bridge_seen, valid_from) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE numbering SET bridge=?, publisher=?, serial=?, edition=?, page=?, bridge_seen=?, valid_from=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE numbering SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM numbering WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'bridge': 'code', 'publisher': 'text', 'serial': 'code', 'edition': 'int:1:99', 'page': 'int:1:3000', 'bridge_seen': 'int:1:1000000', 'valid_from': 'int:19000101:21000101'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    publisher = read(body, 'publisher')
    serial = read(body, 'serial', 'code')
    on = read(body, 'on', 'int:19000101:21000101')
    from domain.translations import evaluate as language_bridge
    leaves = rows(conn, """SELECT * FROM numbering WHERE publisher=? AND serial=?
        AND withdrawn=0 AND valid_from<=? ORDER BY edition DESC, valid_from DESC, code""", (publisher, serial, on))
    for page in leaves:
        bridge = language_bridge(conn, {'code': page['bridge']}, role)
        if bridge['status'] == 'aligned' and bridge['bridge_revision'] == page['bridge_seen']:
            return {'status': 'catalogued', 'issue': bridge['issue'], 'edition': page['edition'],
                    'page': page['page'], 'leaf': page['code'], 'leaf_revision': page['revision']}
    return {'status': 'uncatalogued', 'issue': None}
