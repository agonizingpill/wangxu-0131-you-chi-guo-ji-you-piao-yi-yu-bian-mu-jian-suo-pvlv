"""邮商异语题签的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PhilatelicNamesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-collector-name', {'code': 'NAME-FR', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-collector-name', {'code': 'NAME-FR'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'NAME-FR', 'issue': 'SC-WIN-38', 'locale': 'fr', 'phrase': 'Fête du fleuve', 'source': 'Exchange annotation 14', 'certainty': 0.97, 'scope': 'issue'}
        payload['code'] = ' bad / internal '
        self.rejected('register-collector-name', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-collector-name')['items']), 2)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-collector-name', {'code': 'NAME-FR', 'issue': 'SC-WIN-38', 'locale': 'fr', 'phrase': 'Fête du fleuve', 'source': 'Exchange annotation 14', 'certainty': 0.97, 'scope': 'issue'}, 'duplicate_code')
        history = self.call('revisions-collector-name', {'code': 'NAME-FR'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'NAME-FR')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-collector-name', {'code': 'NAME-FR', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-collector-name', {'code': 'NAME-FR'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-collector-name', {'code': 'NAME-FR', 'if_revision': 1})
        self.assertNotIn('NAME-FR', [row['code'] for row in self.call('browse-collector-name')['items']])
        changes = self.call('revisions-collector-name', {'code': 'NAME-FR'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-collector-name', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-collector-name', {'issue': 'SC-WIN-38'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'NAME-FR' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-collector-name', {'code': 'NAME-FR', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-collector-name', {'code': 'NAME-FR'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-collector-name', {'code': 'NAME-FR', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-collector-name', {'code': 'NAME-FR'})['revisions']), 1)

    def test_diacritics_fold(self):
        result = self.call('find-collector-name', {'locale': 'fr', 'query': 'Fete fleuve'})
        self.assertEqual(result['status'], 'resolved')

    def test_pasted_punctuation_requires_review(self):
        result = self.call('find-collector-name', {'locale': 'de', 'query': '... ?'})
        self.assertEqual(result['status'], 'dirty_label')
