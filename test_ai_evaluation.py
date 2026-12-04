import unittest
from ai_evaluation import validate, RUBRIC

class EvaluationTests(unittest.TestCase):
    def row(self):
        return dict(breakdown={k:1 for k in RUBRIC},reason='Visible reaction at 2s.',improvements='Keep the complete ending.',start=0,end=10,platform='TikTok')
    def test_total_computed_from_rubric(self):
        row=self.row();row['score']=100
        self.assertEqual(validate(row,10)['score'],6)
    def test_rejects_invalid_scores(self):
        for value in (26,-1,float('nan'),True,'25'):
            row=self.row();row['breakdown']['hook']=value
            with self.assertRaises(ValueError):validate(row,10)
    def test_rejects_outside_timestamps(self):
        row=self.row();row['end']=11
        with self.assertRaises(ValueError):validate(row,10)
    def test_requires_complete_breakdown(self):
        row=self.row();del row['breakdown']['quality']
        with self.assertRaises(ValueError):validate(row,10)

if __name__=='__main__':unittest.main()
