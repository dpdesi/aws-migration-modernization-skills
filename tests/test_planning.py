import unittest
from cloud_assessment.decision import assess_workload,record_review
from cloud_assessment.planning import plan_waves
from cloud_assessment.domain import AssessmentError
from .fixtures import workload,evaluated,review_for,POLICY,CATALOGUE

def result(wid,chosen="gcp-rehost-compute"):
    d=assess_workload(evaluated(workload(wid),{chosen:4}),"gcp",POLICY,CATALOGUE)
    return record_review(d,review_for(d))

class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.a=result("A");self.b=result("B")
        self.c={"max_wave_size":2,"foundation_readiness":{"project-vending":"ready"},"team_capacity":{"example-team":2},"tool_capacity":{"migrate":2},"workload_metadata":{"A":{"duration_days":2,"tool":"migrate"},"B":{"duration_days":2,"tool":"migrate"}}}
    def plan(self,ds=None,deps=None,extra=None):
        return plan_waves({"decisions":ds or [self.a,self.b]},{"dependencies":deps or []},self.c|(extra or {}))
    def test_dependency_precedes(self):
        r=self.plan(deps=[{"from":"B","to":"A","type":"hard"}])
        self.assertEqual([w["workload_ids"] for w in r["waves"]],[["A"],["B"]])
        self.assertFalse(r["waves"][0]["execution_authorised"])
    def test_cycle_blocked(self):
        d=[{"from":"B","to":"A","type":"hard"},{"from":"A","to":"B","type":"hard"}]
        self.assertFalse(self.plan(deps=d)["waves"])
        self.assertEqual(len(self.plan(deps=d)["blocked_groups"]),2)
    def test_approved_atomic_move_group(self):
        d=[{"from":"B","to":"A","type":"hard"},{"from":"A","to":"B","type":"hard"}]
        r=self.plan(deps=d,extra={"move_groups":[{"id":"AB","workload_ids":["A","B"],"atomic":True,"cutover_evidence_ref":"synthetic"}]})
        self.assertEqual(len(r["waves"]),1);self.assertEqual(r["waves"][0]["workload_ids"],["A","B"])
    def test_retained_dependency_requires_coexistence(self):
        c=result("C","source-retain")
        d=[{"from":"B","to":"C","type":"hard"}]
        r=self.plan(ds=[self.a,self.b,c],deps=d)
        self.assertIn("workload:B",r["blocked_groups"])
        d=[{"from":"B","to":"C","type":"coexistent","validated":True,"evidence_ref":"synthetic"}]
        self.assertNotIn("workload:B",self.plan(ds=[self.a,self.b,c],deps=d)["blocked_groups"])
    def test_missing_provider(self):
        r=self.plan(deps=[{"from":"B","to":"not-in-inventory","type":"hard"}])
        self.assertIn("workload:B",r["blocked_groups"])
    def test_blackouts_and_capacity(self):
        r=self.plan(extra={"start_date":"2027-01-01","blackout_windows":[{"start":"2027-01-01","end":"2027-01-03"}],"max_wave_size":1})
        self.assertEqual(r["waves"][0]["dates"]["start"],"2027-01-04")
        self.assertEqual(r["waves"][1]["dates"]["start"],"2027-01-06")
        self.assertEqual(len(r["waves"]),2)
    def test_deadline_blocks(self):
        self.a["exit_deadline"]="2027-01-02"
        r=self.plan(extra={"start_date":"2027-01-01","blackout_windows":[{"start":"2027-01-01","end":"2027-01-03"}],"max_wave_size":1})
        self.assertIn("workload:A",r["blocked_groups"])
    def test_deadline_precedes_criticality(self):
        self.a["criticality"]="low";self.b["criticality"]="high"
        self.b["exit_deadline"]="2027-01-02"
        r=self.plan(extra={"start_date":"2027-01-01","max_wave_size":1})
        self.assertFalse(r["blocked_groups"])
        self.assertEqual([w["workload_ids"] for w in r["waves"]],[["B"],["A"]])
        self.assertEqual(r["waves"][0]["dates"]["end"],"2027-01-02")
    def test_deadline_does_not_block_feasible_separate_group(self):
        self.b["exit_deadline"]="2027-01-01"
        self.c["workload_metadata"]["B"]["duration_days"]=1
        r=self.plan(extra={"start_date":"2027-01-01"})
        self.assertFalse(r["blocked_groups"])
        self.assertEqual([w["workload_ids"] for w in r["waves"]],[["B"],["A"]])
    def test_deadline_prioritises_prerequisite(self):
        c=result("C");self.a["criticality"]="high"
        self.b["exit_deadline"]="2027-01-04"
        self.c["workload_metadata"]["C"]={"duration_days":2,"tool":"migrate"}
        r=self.plan(ds=[self.a,self.b,c],deps=[{"from":"B","to":"A","type":"hard"}],extra={"start_date":"2027-01-01","max_wave_size":1})
        self.assertFalse(r["blocked_groups"])
        self.assertEqual([w["workload_ids"] for w in r["waves"]],[["A"],["B"],["C"]])
    def test_oversized_atomic_group_blocks_cleanly(self):
        r=self.plan(extra={"max_wave_size":1,"move_groups":[{"id":"AB","workload_ids":["A","B"],"atomic":True,"cutover_evidence_ref":"synthetic"}]})
        self.assertFalse(r["waves"])
        self.assertIn("AB",r["blocked_groups"])
    def test_unknown_duration_does_not_erase_dated_deadline(self):
        self.b["exit_deadline"]="2027-01-02"
        self.c["workload_metadata"]["A"].pop("duration_days")
        r=self.plan(extra={"start_date":"2027-01-01"})
        self.assertEqual(r["waves"][0]["workload_ids"],["B"])
        self.assertEqual(r["waves"][0]["dates"]["end"],"2027-01-02")
        self.assertIsNone(r["waves"][1]["dates"])
    def test_foundation_missing_blocks(self):
        self.assertFalse(self.plan(extra={"foundation_readiness":{}})["waves"])
    def test_no_date_if_missing_duration(self):
        self.c["workload_metadata"]["A"].pop("duration_days")
        r=self.plan(extra={"start_date":"2027-01-01","max_wave_size":1})
        self.assertTrue(all(w["dates"] is None for w in r["waves"]))
    def test_unapproved_decision_blocked(self):
        self.a["status"]="proposed";self.a["approval"]={"status":"not_requested"}
        self.assertIn("workload:A",self.plan()["blocked_groups"])
