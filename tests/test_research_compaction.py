import json
import unittest

from measure_research_compaction import MISSION_FACTS, SOURCE, compaction_proof, grade, split_article


class ResearchCompactionEvidenceTests(unittest.TestCase):
    def test_grader_binds_value_and_source_to_mission(self):
        values = {str(mission): {**facts, 'source': SOURCE.format(mission)}
                  for mission, facts in MISSION_FACTS.items()}
        full = grade('Summary.\n```json\n' + json.dumps(values) + '\n```')
        self.assertEqual(full['correct'], full['total'])
        values['12']['source'] = values['11']['source']
        values['13']['landed'] = 0
        checked = grade(json.dumps(values))
        self.assertEqual(checked['correct'], full['total'] - 2)
        self.assertFalse(checked['checks']['12']['source']['correct'])
        self.assertFalse(checked['checks']['13']['landed']['correct'])
        self.assertFalse(grade('{}')['json_found'])

    def test_compaction_needs_replacement_and_later_process_replay(self):
        base = {'session_id': 'fixture', 'launch_id': 'A', 'id': 'p'}
        rows = [
            {**base, 'type': 'compaction/start', 'seq': 1, 'automatic': True, 'generation': 0},
            {**base, 'type': 'compaction/summary', 'seq': 2, 'shadowed_tokens': 5000},
            {**base, 'type': 'compaction/end', 'seq': 4, 'automatic': True, 'generation': 1, 'failed': False},
            {**base, 'type': 'replayed-history', 'generation': 1, 'events': ['p']},
        ]
        self.assertFalse(compaction_proof(rows, 'fixture')[0]['replayed'])
        rows[-1]['launch_id'] = 'B'
        self.assertTrue(compaction_proof(rows, 'fixture')[0]['replayed'])
        rows[2]['generation'] = 0
        self.assertEqual(compaction_proof(rows, 'fixture'), [])
        self.assertEqual(compaction_proof(rows, 'other-session'), [])

    def test_article_packets_do_not_drop_or_duplicate_paragraphs(self):
        original = 'One fact.\n\nA second fact.\n\nA third fact.'
        packets = split_article(original, maximum=18)
        self.assertEqual(len(packets), 3)
        self.assertEqual('\n\n'.join(packets), original)


if __name__ == '__main__':
    unittest.main()
