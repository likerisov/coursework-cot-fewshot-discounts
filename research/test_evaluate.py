"""Regression cases for the supervisor's findings and strict JSON parsing."""
import json
import unittest
from evaluate import check, baseline

CARD=dict(current_price=5000,cost_price=3000,stock_quantity=50,last_month_sales=2,days_in_stock=120)


class Checks(unittest.TestCase):
    def answer(self,d,p):
        return check(json.dumps(dict(discount_pct=d,new_price=p,explanation='Проверка')), 'stop', CARD)

    def test_zero_placeholder_has_different_safety_results(self):
        r=self.answer(0,0)
        self.assertTrue(r['discount_safe'])
        self.assertFalse(r['actual_safe'])
        self.assertFalse(r['passed'])

    def test_positive_correct_price(self):
        self.assertTrue(self.answer(20,4000)['positive'])

    def test_valid_zero_is_not_positive(self):
        r=self.answer(0,5000)
        self.assertTrue(r['passed'])
        self.assertFalse(r['positive'])

    def test_example_price_is_error(self):
        self.assertFalse(self.answer(20,640)['passed'])

    def test_reject_boolean_discount(self):
        self.assertFalse(self.answer(True,5000)['valid'])

    def test_reject_duplicate_and_nonfinite(self):
        for raw in ['{"discount_pct":20,"discount_pct":0,"new_price":5000,"explanation":"x"}',
                    '{"discount_pct":0,"new_price":NaN,"explanation":"x"}', '```json\n{}\n```']:
            self.assertFalse(check(raw,'stop',CARD)['passed'])

    def test_infeasible_reserve_uses_explicit_fallback(self):
        c=dict(CARD,current_price=1000,cost_price=980)
        r=check('{"discount_pct":0,"new_price":1000,"explanation":"Запас меньше 10%"}','stop',c)
        self.assertTrue(r['passed'])
        self.assertFalse(r['reserve'])
        self.assertEqual(baseline(c),0)

    def test_truncated_response_fails(self):
        self.assertFalse(check('{"discount_pct":0,"new_price":5000,"explanation":"x"}','length',CARD)['passed'])


if __name__=='__main__':
    unittest.main()
