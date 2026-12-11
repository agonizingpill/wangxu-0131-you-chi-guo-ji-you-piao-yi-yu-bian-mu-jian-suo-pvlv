"""邮摊同版核签的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class AdjudicationsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-inspection-receipt', {'code': 'STALL-19', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-inspection-receipt', {'code': 'STALL-19'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'STALL-19', 'leaf': 'LEAF-26', 'issue': 'SC-WIN-38', 'leaf_seen': 1, 'issue_seen': 1, 'h': 13.5, 'v': 14.25, 'buyer_alias': '灶山摊位交换单'}
        payload['code'] = ' bad / internal '
        self.rejected('register-inspection-receipt', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-inspection-receipt')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-inspection-receipt', {'code': 'STALL-19', 'leaf': 'LEAF-26', 'issue': 'SC-WIN-38', 'leaf_seen': 1, 'issue_seen': 1, 'h': 13.5, 'v': 14.25, 'buyer_alias': '灶山摊位交换单'}, 'duplicate_code')
        history = self.call('revisions-inspection-receipt', {'code': 'STALL-19'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'STALL-19')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-inspection-receipt', {'code': 'STALL-19', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-inspection-receipt', {'code': 'STALL-19'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-inspection-receipt', {'code': 'STALL-19', 'if_revision': 1})
        self.assertNotIn('STALL-19', [row['code'] for row in self.call('browse-inspection-receipt')['items']])
        changes = self.call('revisions-inspection-receipt', {'code': 'STALL-19'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-inspection-receipt', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-inspection-receipt', {'leaf': 'LEAF-26'}, 'viewer')['items']
        self.assertTrue(any(row['code'] == 'STALL-19' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-inspection-receipt', {'code': 'STALL-19', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-inspection-receipt', {'code': 'STALL-19'}, 'viewer')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-inspection-receipt', {'code': 'STALL-19', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-inspection-receipt', {'code': 'STALL-19'})['revisions']), 1)

    def test_withdrawn_leaf_invalidates_stall_receipt(self):
        self.call('withdraw-catalog-leaf', {'code':'LEAF-26','if_revision':1})
        self.assertEqual(self.call('check-inspection-receipt', {'code':'STALL-19'})['status'], 'superseded')

    def test_physical_and_document_evidence_agree(self):
        result = self.call('check-inspection-receipt', {'code': 'STALL-19'})
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['edition'], 26)

    def test_fabricated_receipt_rejected(self):
        self.rejected('check-inspection-receipt', {'code': 'STALL-404'}, 'unknown_reference')
