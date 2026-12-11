"""发行齿孔台账的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PostageIssuesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-issue', {'code': 'SC-WIN-38', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-issue', {'code': 'SC-WIN-38'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'SC-WIN-38', 'country': 'SC', 'period': 1938, 'face_value': 20, 'horizontal': 13.5, 'vertical': 14.25, 'printing': '铜版', 'reference': '未裁档边上册 12 号'}
        payload['code'] = ' bad / internal '
        self.rejected('register-issue', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-issue')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-issue', {'code': 'SC-WIN-38', 'country': 'SC', 'period': 1938, 'face_value': 20, 'horizontal': 13.5, 'vertical': 14.25, 'printing': '铜版', 'reference': '未裁档边上册 12 号'}, 'duplicate_code')
        history = self.call('revisions-issue', {'code': 'SC-WIN-38'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'SC-WIN-38')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-issue', {'code': 'SC-WIN-38', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-issue', {'code': 'SC-WIN-38'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-issue', {'code': 'SC-WIN-38', 'if_revision': 1})
        self.assertNotIn('SC-WIN-38', [row['code'] for row in self.call('browse-issue')['items']])
        changes = self.call('revisions-issue', {'code': 'SC-WIN-38'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-issue', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-issue', {'country': 'SC'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'SC-WIN-38' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-issue', {'code': 'SC-WIN-38', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-issue', {'code': 'SC-WIN-38'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-issue', {'code': 'SC-WIN-38', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-issue', {'code': 'SC-WIN-38'})['revisions']), 1)

    def test_axes_are_not_interchangeable(self):
        result = self.call('compare-perforations', {'country': 'SC', 'h': 14.25, 'v': 13.5})
        self.assertEqual(result['status'], 'axes_review')

    def test_unrelated_country_remains_unmatched(self):
        result = self.call('compare-perforations', {'country': 'NO', 'h': 13.5, 'v': 14.25})
        self.assertEqual(result['status'], 'unmatched')
