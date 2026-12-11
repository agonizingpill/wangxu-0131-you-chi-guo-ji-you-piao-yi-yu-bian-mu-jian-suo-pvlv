"""异语同版桥接的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class TranslationsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-translation', {'code': 'BR-FR-DE', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-translation', {'code': 'BR-FR-DE'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'BR-FR-DE', 'left_name': 'NAME-FR', 'right_name': 'NAME-DE', 'decision': 'same', 'witness': '排印铭记和横齿', 'left_seen': 1, 'right_seen': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-translation', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-translation')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-translation', {'code': 'BR-FR-DE', 'left_name': 'NAME-FR', 'right_name': 'NAME-DE', 'decision': 'same', 'witness': '排印铭记和横齿', 'left_seen': 1, 'right_seen': 1}, 'duplicate_code')
        history = self.call('revisions-translation', {'code': 'BR-FR-DE'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'BR-FR-DE')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-translation', {'code': 'BR-FR-DE', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-translation', {'code': 'BR-FR-DE'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-translation', {'code': 'BR-FR-DE', 'if_revision': 1})
        self.assertNotIn('BR-FR-DE', [row['code'] for row in self.call('browse-translation')['items']])
        changes = self.call('revisions-translation', {'code': 'BR-FR-DE'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-translation', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-translation', {'left_name': 'NAME-FR'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'BR-FR-DE' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-translation', {'code': 'BR-FR-DE', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-translation', {'code': 'BR-FR-DE'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-translation', {'code': 'BR-FR-DE', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-translation', {'code': 'BR-FR-DE'})['revisions']), 1)

    def test_amended_name_invalidates_bridge(self):
        self.call('revise-collector-name', {'code':'NAME-DE','if_revision':1,'phrase':'Flussfeier Original'})
        result = self.call('inspect-language-bridge', {'code':'BR-FR-DE'})
        self.assertEqual(result['status'], 'stale_bridge')
        self.assertIsNone(result['issue'])

    def test_current_bridge_has_evidence(self):
        result = self.call('inspect-language-bridge', {'code': 'BR-FR-DE'})
        self.assertEqual(result['status'], 'aligned')
        self.assertEqual(result['issue'], 'SC-WIN-38')
