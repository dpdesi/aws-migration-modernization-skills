import unittest
from cloud_assessment.economics import compare_cost
from cloud_assessment.domain import AssessmentError

class CostTests(unittest.TestCase):
    def payload(self):
        def row(s,t,x=0,e=0):return {"source_remaining":{"total":s},"target_running":{"total":t},"transition":{"labor":x},"exit_costs":{"total":e}}
        return {"currency":"GBP","cost_basis":"fully_loaded","comparison_basis":"synthetic common demand and availability",
                "horizon_months":4,"baseline_monthly":[{"run":100}]*4,
                "options":[{"candidate_id":"example","scenario":"base","assumptions":["synthetic rate; no discount"],
                            "unconfirmed_discount_included":False,"steady_state_from_month":2,
                            "monthly":[row(100,50,30),row(0,50),row(0,50),row(0,50)]}]}
    def test_dual_running_and_break_even(self):
        d=compare_cost(self.payload());o=d["options"][0]
        self.assertEqual(d["baseline_total"],"400.00")
        self.assertEqual(o["total"],"330.00")
        self.assertEqual(o["delta_vs_baseline"],"70.00")
        self.assertEqual(o["break_even_month_after_deficit"],3)
        self.assertEqual(o["steady_state_monthly_run_rate"],"50.00")
        self.assertEqual(o["totals_by_category"]["source_remaining"],"100.00")
    def test_incomplete_schedule(self):
        p=self.payload();p["options"][0]["monthly"].pop()
        with self.assertRaises(AssessmentError):compare_cost(p)
    def test_unconfirmed_discount(self):
        p=self.payload();p["options"][0]["unconfirmed_discount_included"]=True
        with self.assertRaises(AssessmentError):compare_cost(p)
    def test_non_numeric(self):
        p=self.payload();p["baseline_monthly"][0]["run"]=True
        with self.assertRaises(AssessmentError):compare_cost(p)
