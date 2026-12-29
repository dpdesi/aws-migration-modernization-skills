import unittest
from copy import deepcopy
from cloud_assessment.decision import assess_workload,assess_inventory,record_review
from cloud_assessment.domain import AssessmentError,validate_inventory
from cloud_assessment.providers import normalize_json
from .fixtures import workload,evaluated,review_for,POLICY,CATALOGUE
class DecisionTests(unittest.TestCase):
    def test_incomplete_vm_never_defaults_rehost(self):
        w=workload();w["owner_id"]=None;w["components"][0]["deployment_model"]=None
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"needs_evidence");self.assertIsNone(d["recommended_candidate_id"])
    def test_compare_two_eligible_candidates(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":4,"gcp-rehost-compute":2})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"proposed");self.assertEqual(d["recommended_candidate_id"],"gcp-replatform-cloud-run")
        self.assertEqual(d,assess_workload(w,"gcp",POLICY,CATALOGUE))
    def test_gate_overrides_score(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":5,"gcp-rehost-compute":2})
        w["candidate_evaluations"]["gcp-replatform-cloud-run"]["gates"]["data_residency"]["status"]="fail"
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["recommended_candidate_id"],"gcp-rehost-compute")
    def test_unknown_gcp_dotnet_compatibility_blocks(self):
        w=evaluated(workload(source="onprem"),{"gcp-replatform-cloud-run":5,"gcp-rehost-compute":2})
        w["candidate_evaluations"]["gcp-replatform-cloud-run"]["gates"]["compatibility"]["status"]="unknown"
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"needs_evidence")
        self.assertIsNone(d["recommended_candidate_id"])
        self.assertEqual(d["leading_eligible_candidate_id"],"gcp-rehost-compute")
    def test_missing_metric_blocks_ranking(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":4,"gcp-rehost-compute":2})
        del w["candidate_evaluations"]["gcp-replatform-cloud-run"]["metrics"]["run_cost"]
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"needs_evidence");self.assertIsNone(d["recommended_candidate_id"])
    def test_missing_target_component_mapping_blocks(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":4})
        w["candidate_evaluations"]["gcp-replatform-cloud-run"]["target_components"]=[]
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE)["status"],"needs_evidence")
    def test_database_candidates(self):
        w=evaluated(workload(kind="database",model="managed"),{"gcp-replatform-database":4,"source-retain":2})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["recommended_candidate_id"],"gcp-replatform-database")
        self.assertEqual(next(c for c in d["candidates"] if c["candidate_id"]=="gcp-rehost-compute")["eligibility"],"ineligible")
    def test_no_eligible_candidate(self):
        d=assess_workload(evaluated(workload(),{}),"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"no_eligible_candidate")
    def test_idle_does_not_mean_retire(self):
        w=evaluated(workload(),{"retire":5,"source-retain":2})
        w["candidate_evaluations"]["retire"]["gates"]["usage_and_dependencies"]["status"]="unknown"
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"needs_evidence");self.assertIsNone(d["recommended_candidate_id"])
    def test_retire_requires_owner_review(self):
        w=evaluated(workload(),{"retire":5})
        del w["candidate_evaluations"]["retire"]["gates"]["business_owner_support"]
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE)["status"],"needs_evidence")
    def test_tie_needs_human_review(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":3,"gcp-rehost-compute":3})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        self.assertEqual(d["status"],"needs_review");self.assertIsNone(d["recommended_candidate_id"])
        approved=record_review(d,review_for(d,"gcp-rehost-compute"))
        self.assertEqual(approved["status"],"approved")
    def test_review_and_stale(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":4,"gcp-rehost-compute":2})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        a=record_review(d,review_for(d));self.assertEqual(a["approval"]["status"],"approved")
        self.assertTrue(a["execution_handoff"]["requires_separate_execution_authorisation"])
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE,a)["status"],"approved")
        w["name"]="Fictional changed"
        stale=assess_workload(w,"gcp",POLICY,CATALOGUE,a)
        self.assertEqual(stale["approval"]["status"],"stale")
    def test_prior_review_cannot_override_blocked_current_result(self):
        w=evaluated(workload(),{"gcp-rehost-compute":4,"gcp-replatform-cloud-run":3})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        prior=record_review(d,review_for(d))
        w["candidate_evaluations"]["gcp-replatform-cloud-run"]["gates"]["compatibility"]["status"]="unknown"
        current=assess_workload(w,"gcp",POLICY,CATALOGUE)
        # Even if an inconsistent prior claims this input hash, gates still win.
        prior["input_hash"]=prior["approval"]["input_hash"]=current["input_hash"]
        checked=assess_workload(w,"gcp",POLICY,CATALOGUE,prior)
        self.assertEqual(checked["status"],"needs_evidence")
        self.assertEqual(checked["approval"]["status"],"stale")
        self.assertIsNone(checked["recommended_candidate_id"])
        self.assertIsNone(checked["execution_handoff"])
    def test_tie_review_carry_forward_still_valid(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":3,"gcp-rehost-compute":3})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        approved=record_review(d,review_for(d,"gcp-rehost-compute"))
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE,approved),approved)
    def test_prior_review_requires_valid_metadata_and_rebuilds_handoff(self):
        w=evaluated(workload(),{"gcp-rehost-compute":4})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        approved=record_review(d,review_for(d))
        tampered=deepcopy(approved);tampered["execution_handoff"]["requires_separate_execution_authorisation"]=False
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE,tampered),approved)
        tampered["approval"]["reviewer_id"]=""
        checked=assess_workload(w,"gcp",POLICY,CATALOGUE,tampered)
        self.assertEqual(checked["status"],"proposed")
        self.assertEqual(checked["approval"]["status"],"stale")
        self.assertIsNone(checked["execution_handoff"])
    def test_import_issues_clear_prior_execution_handoff(self):
        w=evaluated(workload(),{"gcp-rehost-compute":4})
        d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        prior=record_review(d,review_for(d))
        checked=assess_inventory({"workloads":[w],"import_issues":["conflict"]},"gcp",POLICY,CATALOGUE,{"decisions":[prior]})["decisions"][0]
        self.assertEqual(checked["status"],"needs_evidence")
        self.assertIsNone(checked["execution_handoff"])
    def test_reviewer_cannot_approve_unknown(self):
        w=workload();d=assess_workload(w,"gcp",POLICY,CATALOGUE)
        with self.assertRaises(AssessmentError):record_review(d,review_for(d,"gcp-rehost-compute"))
    def test_bad_evidence_refs_and_stale(self):
        w=evaluated(workload(),{"gcp-replatform-cloud-run":5})
        w["candidate_evaluations"]["gcp-replatform-cloud-run"]["gates"]["security"]["evidence_refs"]=["not-found"]
        d=assess_workload(w,"gcp",POLICY,CATALOGUE);self.assertEqual(d["status"],"needs_evidence")
        w["evidence"][0]["observed_at"]="2020-01-01T00:00:00Z"
        self.assertEqual(assess_workload(w,"gcp",POLICY,CATALOGUE)["status"],"needs_evidence")
    def test_remove_mandatory_gate_refused(self):
        pol=deepcopy(POLICY);pol["common_target_gates"].remove("security")
        with self.assertRaises(AssessmentError):assess_workload(workload(),"gcp",pol,CATALOGUE)
    def test_mixed_components_preserved(self):
        w=workload()
        w["components"].append({"id":"legacy-db","kind":"database","engine":"sqlserver","deployment_model":"vm",
                                 "source_platform":"onprem","source_estate_id":"synthetic-dc","evidence_refs":[w["evidence"][0]["id"]]})
        self.assertTrue(validate_inventory(w,POLICY)["ready"])
        self.assertEqual(normalize_json(w,"aws")["workloads"][0]["components"][1]["source_platform"],"onprem")
    def test_duplicate_ids(self):
        with self.assertRaises(AssessmentError):assess_inventory({"workloads":[workload(),workload()]},"gcp",POLICY,CATALOGUE)
