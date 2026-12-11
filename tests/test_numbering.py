"""印本目录编次的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class NumberingTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-catalog-leaf', {'code': 'LEAF-26', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-catalog-leaf', {'code': 'LEAF-26'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'LEAF-26', 'bridge': 'BR-FR-DE', 'publisher': 'North Ledger', 'serial': '246B', 'edition': 26, 'page': 73, 'bridge_seen': 1, 'valid_from': 20250101}
        payload['code'] = ' bad / internal '
        self.rejected('register-catalog-leaf', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-catalog-leaf')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-catalog-leaf', {'code': 'LEAF-26', 'bridge': 'BR-FR-DE', 'publisher': 'North Ledger', 'serial': '246B', 'edition': 26, 'page': 73, 'bridge_seen': 1, 'valid_from': 20250101}, 'duplicate_code')
        history = self.call('revisions-catalog-leaf', {'code': 'LEAF-26'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'LEAF-26')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-catalog-leaf', {'code': 'LEAF-26', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-catalog-leaf', {'code': 'LEAF-26'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-catalog-leaf', {'code': 'LEAF-26', 'if_revision': 1})
        self.assertNotIn('LEAF-26', [row['code'] for row in self.call('browse-catalog-leaf')['items']])
        changes = self.call('revisions-catalog-leaf', {'code': 'LEAF-26'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-catalog-leaf', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-catalog-leaf', {'bridge': 'BR-FR-DE'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'LEAF-26' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-catalog-leaf', {'code': 'LEAF-26', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-catalog-leaf', {'code': 'LEAF-26'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-catalog-leaf', {'code': 'LEAF-26', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-catalog-leaf', {'code': 'LEAF-26'})['revisions']), 1)

    def test_record_effective_on_calendar(self):
        result = self.call('catalog-number', {'publisher': 'North Ledger', 'serial': '246B', 'on': 20260329})
        self.assertEqual(result['status'], 'catalogued')
        self.assertEqual(result['page'], 73)

    def test_future_leaf_is_invisible(self):
        result = self.call('catalog-number', {'publisher': 'North Ledger', 'serial': '246B', 'on': 20240101})
        self.assertEqual(result['status'], 'uncatalogued')
