"""用实测齿孔复验在线目录，拒绝引用已替换的印本页。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('leaf', 'issue', 'leaf_seen', 'issue_seen', 'h', 'v', 'buyer_alias')
TABLE = 'adjudications'


def values_for(conn, body):
    values = {
        'leaf': read(body, 'leaf', 'code'),
        'issue': read(body, 'issue', 'code'),
        'leaf_seen': read(body, 'leaf_seen', 'int:1:1000000'),
        'issue_seen': read(body, 'issue_seen', 'int:1:1000000'),
        'h': read(body, 'h', 'real:5:25'),
        'v': read(body, 'v', 'real:5:25'),
        'buyer_alias': read(body, 'buyer_alias', 'text'),
    }
    require(conn, 'numbering', values['leaf'], live=True)
    require(conn, 'postage_issues', values['issue'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM adjudications_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO adjudications_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO adjudications(code, leaf, issue, leaf_seen, issue_seen, h, v, buyer_alias) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE adjudications SET leaf=?, issue=?, leaf_seen=?, issue_seen=?, h=?, v=?, buyer_alias=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE adjudications SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM adjudications WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'leaf': 'code', 'issue': 'code', 'leaf_seen': 'int:1:1000000', 'issue_seen': 'int:1:1000000', 'h': 'real:5:25', 'v': 'real:5:25', 'buyer_alias': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    receipt = require(conn, TABLE, read(body, 'code', 'code'))
    leaf = require(conn, 'numbering', receipt['leaf'])
    issue = require(conn, 'postage_issues', receipt['issue'])
    if receipt['withdrawn'] or leaf['withdrawn'] or issue['withdrawn'] or (
            receipt['leaf_seen'], receipt['issue_seen']) != (leaf['revision'], issue['revision']):
        return {'status': 'superseded', 'receipt': receipt['code']}
    from domain import numbering, postage_issues
    options = postage_issues.evaluate(conn, {'country': issue['country'], 'h': receipt['h'], 'v': receipt['v']}, role)
    page = numbering.evaluate(conn, {'publisher': leaf['publisher'], 'serial': leaf['serial'], 'on': leaf['valid_from']}, role)
    verified = page['status'] == 'catalogued' and page['leaf'] == leaf['code'] and bool(options['matches']) and (
        options['matches'][0]['code'] == issue['code'] == page['issue'])
    return {'status': 'ready' if verified else 'requires_inspection', 'receipt': receipt['code'],
            'issue': issue['code'] if verified else None, 'edition': page.get('edition') if verified else None}
