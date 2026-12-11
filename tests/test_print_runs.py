"""印本索引：撤回译证的降级、定班、密封印次与补证后的散查。"""
from statistics import median
from time import perf_counter

from tests.setup_case import Scenario

PUBLISHER = 'Bulk Press'
OLD_BRIDGE = 'BR-OLD'
LIVE_NEW_BRIDGE = 'BR-LIVE-NEW'
DROPPED_NEW_BRIDGE = 'BR-DROPPED-NEW'


class PrintRunTests(Scenario):
    def setUp(self):
        super().setUp()
        for code in (OLD_BRIDGE, LIVE_NEW_BRIDGE, DROPPED_NEW_BRIDGE):
            self.call('register-translation', {
                'code': code, 'left_name': 'NAME-FR', 'right_name': 'NAME-DE',
                'decision': 'same', 'witness': '排印铭记和横齿', 'left_seen': 1, 'right_seen': 1})
        self.serials = [f'S{n:03d}' for n in range(1, 65)]
        for index, serial in enumerate(self.serials, start=1):
            self.leaf(serial, 'A', 1, index, OLD_BRIDGE)
            shared = LIVE_NEW_BRIDGE if index <= 32 else DROPPED_NEW_BRIDGE
            self.leaf(serial, 'B', 2, 1000 + index, shared)

    def leaf(self, serial, suffix, edition, page, bridge):
        self.call('register-catalog-leaf', {
            'code': f'K-{serial}-{suffix}', 'bridge': bridge, 'publisher': PUBLISHER,
            'serial': serial, 'edition': edition, 'page': page,
            'bridge_seen': 1, 'valid_from': 20250101})

    def test_withdrawn_new_certificate_falls_back_to_old_page(self):
        before = self.call('catalog-number', {'publisher': PUBLISHER, 'serial': 'S040', 'on': 20260101})
        self.assertEqual((before['edition'], before['page']), (2, 1040))
        self.call('withdraw-translation', {'code': DROPPED_NEW_BRIDGE, 'if_revision': 1})
        after = self.call('catalog-number', {'publisher': PUBLISHER, 'serial': 'S040', 'on': 20260101})
        self.assertEqual(after['status'], 'catalogued')
        self.assertEqual((after['edition'], after['page'], after['leaf']), (1, 40, 'K-S040-A'))

    def test_sealed_run_marks_missing_and_keeps_old_pages(self):
        self.call('withdraw-translation', {'code': DROPPED_NEW_BRIDGE, 'if_revision': 1})
        result = self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'noon',
            'serials': self.serials})
        self.assertEqual(result['status'], 'sealed')
        self.assertEqual(result['serial_count'], 64)
        self.assertEqual(result['page_count'], 64)
        pages = {entry['serial']: entry for entry in result['entries']}
        self.assertEqual((pages['S001']['page'], pages['S001']['state']), (1001, 'page'))
        self.assertEqual((pages['S040']['page'], pages['S040']['state']), (40, 'page'))

    def test_preview_recommends_noon_when_supplement_is_pending(self):
        self.call('withdraw-translation', {'code': DROPPED_NEW_BRIDGE, 'if_revision': 1})
        preview = self.call('preview-print-run', {
            'publisher': PUBLISHER, 'use_on': 20260101, 'serials': self.serials})
        self.assertEqual(preview['shift'], 'noon')
        self.assertEqual(preview['pending_count'], 32)

    def test_preview_recommends_early_when_nothing_is_pending(self):
        preview = self.call('preview-print-run', {
            'publisher': PUBLISHER, 'use_on': 20260101, 'serials': self.serials})
        self.assertEqual(preview['shift'], 'early')
        self.assertEqual(preview['pending_count'], 0)

    def test_uncitable_serial_keeps_position_with_missing_mark(self):
        self.call('register-catalog-leaf', {
            'code': 'K-EX-1', 'bridge': OLD_BRIDGE, 'publisher': PUBLISHER,
            'serial': 'S999', 'edition': 1, 'page': 5, 'bridge_seen': 1, 'valid_from': 20991231})
        preview = self.call('preview-print-run', {
            'publisher': PUBLISHER, 'use_on': 20260101, 'serials': ['S001', 'S999']})
        entries = {entry['serial']: entry for entry in preview['entries']}
        self.assertEqual(entries['S999']['state'], 'missing')
        self.assertEqual([entry['serial'] for entry in preview['entries']], ['S001', 'S999'])

    def test_late_supplement_is_visible_to_point_lookup_but_not_the_sealed_run(self):
        self.call('withdraw-translation', {'code': DROPPED_NEW_BRIDGE, 'if_revision': 1})
        self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'noon',
            'serials': self.serials})
        # The publisher sends a fresh certificate; the newer edition becomes citable.
        self.call('register-translation', {
            'code': 'BR-SUPPLEMENT', 'left_name': 'NAME-FR', 'right_name': 'NAME-DE',
            'decision': 'same', 'witness': '补证', 'left_seen': 1, 'right_seen': 1})
        self.call('register-catalog-leaf', {
            'code': 'K-S040-C', 'bridge': 'BR-SUPPLEMENT', 'publisher': PUBLISHER,
            'serial': 'S040', 'edition': 3, 'page': 2040, 'bridge_seen': 1, 'valid_from': 20250101})

        point = self.call('catalog-number', {'publisher': PUBLISHER, 'serial': 'S040', 'on': 20260101})
        self.assertEqual((point['edition'], point['page']), (3, 2040))

        sealed = self.call('get-print-run', {'code': 'RUN-1'})
        entry = next(item for item in sealed['entries'] if item['serial'] == 'S040')
        self.assertEqual((entry['edition'], entry['page'], entry['state']), (1, 40, 'page'))

    def test_retry_after_lost_receipt_does_not_reprint_or_reschedule(self):
        first = self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'early',
            'serials': self.serials})
        second = self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'serials': self.serials})
        self.assertEqual(second, first)
        self.assertEqual(second['shift'], 'early')
        runs = self.call('browse-print-run', {'publisher': PUBLISHER})['items']
        self.assertEqual([run['code'] for run in runs], ['RUN-1'])

    def test_retry_cannot_change_the_sealed_shift(self):
        self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'early',
            'serials': self.serials})
        self.rejected('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'noon',
            'serials': self.serials}, 'conflicting_shift')

    def test_retry_with_different_contents_conflicts(self):
        self.call('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260101, 'shift': 'early',
            'serials': self.serials})
        self.rejected('submit-print-run', {
            'code': 'RUN-1', 'publisher': PUBLISHER, 'use_on': 20260102, 'shift': 'early',
            'serials': self.serials}, 'duplicate_code')

    def test_five_runs_seal_and_read_whole_index_within_budget(self):
        self.call('withdraw-translation', {'code': DROPPED_NEW_BRIDGE, 'if_revision': 1})

        def batch(offset):
            timings = []
            for run in range(1, 6):
                code = f'RUN-{offset + run}'
                started = perf_counter()
                self.call('submit-print-run', {
                    'code': code, 'publisher': PUBLISHER, 'use_on': 20260101,
                    'serials': self.serials})
                sealed = self.call('get-print-run', {'code': code})
                timings.append((perf_counter() - started) * 1000)
                self.assertEqual(len(sealed['entries']), 64)
            return median(timings)

        # Confirm the budget on the best of a few batches so a transient host
        # stall does not make an otherwise fast run look slow.
        self.assertLess(min(batch(offset) for offset in (0, 10, 20)), 90)
