"""Seal a print-run index so each serial maps to a printed page or a missing mark.

A run freezes the pages that were citable when the job went to press. Later
supplement certificates may make a fresher page visible to a point lookup, but
the sealed entries stay exactly as printed.
"""
import json
from domain import numbering, translations
from runtime.errors import BusinessError
from runtime.records import expect, pick, read, rows

TABLE = 'print_runs'
ENTRY = 'print_run_entries'
SHIFTS = ('early', 'noon')


def _serials(conn, body, publisher):
    supplied = body.get('serials')
    if supplied is None:
        return [row['serial'] for row in rows(
            conn, 'SELECT DISTINCT serial FROM numbering WHERE publisher=? ORDER BY serial', (publisher,))]
    if not isinstance(supplied, list) or not 1 <= len(supplied) <= 500:
        raise BusinessError('serials must be a non-empty list', 400, code='invalid_field')
    seen = {}
    for item in supplied:
        serial = read({'serial': item}, 'serial', 'text')
        seen.setdefault(serial, None)
    return list(seen)


def _bridges(conn, codes):
    """Evaluate each referenced bridge once so a 64-number run stays a single pass."""
    known = {}
    for code in sorted(set(codes)):
        outcome = translations.evaluate(conn, {'code': code}, 'viewer')
        known[code] = outcome['status'] == 'aligned', outcome['bridge_revision']
    return known


def _plan(conn, publisher, on, serials):
    leaves = rows(conn, """SELECT * FROM numbering
        WHERE publisher=? AND withdrawn=0 AND valid_from<=?
        ORDER BY serial, edition DESC, valid_from DESC, code""", (publisher, on))
    bridges = _bridges(conn, (leaf['bridge'] for leaf in leaves))
    grouped = {}
    for leaf in leaves:
        grouped.setdefault(leaf['serial'], []).append(leaf)
    for serial in serials:
        grouped.setdefault(serial, [])

    entries = []
    for ordinal, serial in enumerate(serials):
        chosen, newer = None, None
        for leaf in grouped[serial]:
            aligned, seen = bridges.get(leaf['bridge'], (False, None))
            citable = aligned and seen == leaf['bridge_seen']
            if citable and chosen is None:
                chosen = leaf
            elif not citable and (newer is None or leaf['edition'] > newer):
                newer = leaf['edition']
        # A higher edition that press-time evidence cannot cite might become
        # citable once the publisher's supplement certificate arrives.
        waiting = newer is not None and (chosen is None or newer > chosen['edition'])
        if chosen is None:
            entries.append({'ordinal': ordinal, 'serial': serial, 'state': 'missing',
                            'leaf': None, 'edition': None, 'page': None,
                            'pending_supplement': int(waiting)})
        else:
            entries.append({'ordinal': ordinal, 'serial': serial, 'state': 'page',
                            'leaf': chosen['code'], 'edition': chosen['edition'],
                            'page': chosen['page'], 'pending_supplement': int(waiting)})
    return entries


def _summary(code, publisher, use_on, shift, entries):
    pages = sum(1 for entry in entries if entry['state'] == 'page')
    pending = sum(entry['pending_supplement'] for entry in entries)
    return {'code': code, 'publisher': publisher, 'use_on': use_on, 'shift': shift,
            'serial_count': len(entries), 'page_count': pages,
            'missing_count': len(entries) - pages, 'pending_count': pending,
            'entries': entries}


def preview(conn, body, role):
    expect(body, ('publisher', 'use_on', 'serials'))
    publisher = read(body, 'publisher', 'text')
    use_on = read(body, 'use_on', 'int:19000101:21000101')
    serials = _serials(conn, body, publisher)
    entries = _plan(conn, publisher, use_on, serials)
    # Prefer the early mailbag when nothing is waiting; otherwise hold for noon,
    # the last shift, where the job still prints even without the supplement.
    recommended = 'noon' if any(entry['pending_supplement'] for entry in entries) else 'early'
    return {**_summary(None, publisher, use_on, recommended, entries), 'status': 'preview'}


def submit(conn, body, role):
    expect(body, ('code', 'publisher', 'use_on', 'shift', 'serials'))
    code = read(body, 'code', 'code')
    publisher = read(body, 'publisher', 'text')
    use_on = read(body, 'use_on', 'int:19000101:21000101')
    serials = _serials(conn, body, publisher)
    previous = pick(conn, TABLE, code)
    if previous is not None:
        return _replay(conn, previous, publisher, use_on, serials,
                       read(body, 'shift', 'choice:early:noon') if 'shift' in body else None)
    shift = read(body, 'shift', 'choice:early:noon') if 'shift' in body else None
    entries = _plan(conn, publisher, use_on, serials)
    if shift is None:
        shift = 'noon' if any(entry['pending_supplement'] for entry in entries) else 'early'
    result = _summary(code, publisher, use_on, shift, entries)
    conn.execute(
        '''INSERT INTO print_runs(code, publisher, use_on, shift, serial_count, page_count,
            missing_count, pending_count) VALUES (?,?,?,?,?,?,?,?)''',
        (code, publisher, use_on, shift, result['serial_count'], result['page_count'],
         result['missing_count'], result['pending_count']),
    )
    for entry in entries:
        conn.execute(
            '''INSERT INTO print_run_entries(run, ordinal, serial, state, leaf, edition, page,
                pending_supplement) VALUES (?,?,?,?,?,?,?,?)''',
            (code, entry['ordinal'], entry['serial'], entry['state'], entry['leaf'],
             entry['edition'], entry['page'], entry['pending_supplement']),
        )
    return {**result, 'status': 'sealed'}


def _replay(conn, previous, publisher, use_on, serials, shift):
    stored = _load(conn, previous['code'])
    if previous['publisher'] != publisher or previous['use_on'] != use_on or \
            {entry['serial'] for entry in stored['entries']} != set(serials):
        raise BusinessError('This print run is already sealed with other contents', code='duplicate_code')
    # A lost receipt is retried against the original run: the sealed shift and
    # pages are returned untouched, even if supplements arrived since. A retry
    # may omit the shift or repeat the sealed one, but must not change it.
    if shift is not None and shift != stored['shift']:
        raise BusinessError('Sealed print run keeps its shift', code='conflicting_shift')
    return {**stored, 'status': 'sealed'}


def _load(conn, code):
    run = pick(conn, TABLE, code)
    if run is None:
        raise BusinessError(f'Unknown print run {code}', 404, code='unknown_reference')
    entries = rows(conn, '''SELECT ordinal, serial, state, leaf, edition, page, pending_supplement
        FROM print_run_entries WHERE run=? ORDER BY ordinal''', (code,))
    return {'code': run['code'], 'publisher': run['publisher'], 'use_on': run['use_on'],
            'shift': run['shift'], 'serial_count': run['serial_count'], 'page_count': run['page_count'],
            'missing_count': run['missing_count'], 'pending_count': run['pending_count'],
            'entries': entries}


def current(conn, body, role):
    expect(body, ('code',))
    return _load(conn, read(body, 'code', 'code'))


def browse(conn, body, role):
    expect(body, ('limit', 'after', 'publisher', 'use_on', 'shift'))
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where, values = [], []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column, policy in (('publisher', 'text'), ('use_on', 'int:19000101:21000101'),
                           ('shift', 'choice:early:noon')):
        if column in body:
            where.append(column + '=?')
            values.append(read(body, column, policy))
    clause = ' AND '.join(where) or '1=1'
    matches = rows(conn, f'SELECT * FROM {TABLE} WHERE {clause} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}
