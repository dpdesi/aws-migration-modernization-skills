import io,json,pathlib,subprocess,sys,tempfile,unittest
from copy import deepcopy
from cloud_assessment.domain import validate_inventory
from cloud_assessment.foundation import assess_foundation
from cloud_assessment.modernization import assess_modernization
from cloud_assessment.providers import normalize_csv,normalize_json
from cloud_assessment.providers.signals import import_signals
from cloud_assessment.decision import assess_workload,record_review
from cloud_assessment.planning import plan_waves
from .fixtures import workload,evaluated,review_for,POLICY,CATALOGUE,ROOT
class AdapterTests(unittest.TestCase):
    def test_legacy_id_and_missing_evidence(self):
        out=normalize_json({"id":"legacy","name":"Synthetic","deployment_target":"vm"},"aws")
        self.assertEqual(out["workloads"][0]["workload_id"],"legacy")
        self.assertFalse(validate_inventory(out,POLICY)["ready"])
        self.assertTrue(out["import_issues"])
    def test_onprem_multicomponent_csv(self):
        with (ROOT/"fixtures/synthetic/onprem_inventory.csv").open() as f:out=normalize_csv(f,"onprem")
        self.assertEqual(len(out["workloads"]),1);self.assertEqual(len(out["workloads"][0]["components"]),2)
        self.assertFalse(validate_inventory(out,POLICY)["ready"])
    def test_normalize_provider_mapping(self):
        s=io.StringIO("application,hostname,name,observed_at\nW,H,Example,2026-12-20\n")
        out=normalize_csv(s,"onprem",{"workload_id":"application","asset_id":"hostname"})
        self.assertEqual(out["workloads"][0]["components"][0]["id"],"H")
    def test_invalid_canonical_target_mismatch(self):
        from cloud_assessment.domain import AssessmentError
        with self.assertRaises(AssessmentError):normalize_json(workload(),"gcp")
    def test_signals_deduplicated_and_underprovisioning_not_savings(self):
        w=workload()
        r={"workload_id":w["workload_id"],"resource_id":"synthetic","finding":"under-provisioned","observed_at":"2026-12-20","source_reference":"synthetic","performance_impact_review":"pass","estimated_monthly_savings_usd":50}
        out=import_signals({"workloads":[w]},{"recommendations":[r,r]},"aws")
        self.assertEqual(len(out["workloads"][0]["optimization_findings"]),1)
        self.assertNotIn("estimated_monthly_savings",out["workloads"][0]["optimization_findings"][0]);self.assertTrue(out["import_issues"])
        self.assertEqual(assess_modernization(out,POLICY)["results"][0]["opportunities"][0]["status"],"requires_evidence")
    def test_foundation_requires_tests_and_human_review(self):
        x=json.loads((ROOT/"fixtures/synthetic/foundation.json").read_text())
        self.assertEqual(assess_foundation(x,POLICY)["foundation_readiness"]["project-vending"],"ready")
        x["capabilities"][0]["tests"][0]["status"]="fail"
        self.assertEqual(assess_foundation(x,POLICY)["foundation_readiness"]["project-vending"],"needs_evidence")
        x["capabilities"][0]["tests"][0]["status"]="pass";x["capabilities"][0]["approval"]={}
        self.assertEqual(assess_foundation(x,POLICY)["foundation_readiness"]["project-vending"],"needs_evidence")
    def test_modernization_no_rightsize_fallback(self):
        w=workload(source="gcp");r=assess_modernization(w,POLICY)["results"][0]
        self.assertEqual(r["opportunities"],[])
    def test_lifecycle_support_evidence(self):
        w=json.loads((ROOT/"fixtures/synthetic/modernization.json").read_text())
        self.assertEqual(assess_modernization(w,POLICY)["results"][0]["status"],"proposed_for_review")
        w["components"][0]["lifecycle"]["status"]="unsupported"
        self.assertEqual(assess_modernization(w,POLICY)["results"][0]["technical_debt"][0]["severity"],"critical")
        del w["components"][0]["lifecycle"]["source_reference"]
        self.assertTrue(assess_modernization(w,POLICY)["results"][0]["unknowns"])
    def test_known_dependency_not_dropped(self):
        a=evaluated(workload("A"),{"gcp-rehost-compute":4})
        b=evaluated(workload("B"),{"gcp-rehost-compute":4})
        b["dependencies"]=[{"provider_workload_id":"A","type":"api","cutover_constraint":"hard","evidence_refs":[b["evidence"][0]["id"]]}]
        ds=[record_review(d,review_for(d)) for d in (assess_workload(w,"gcp",POLICY,CATALOGUE) for w in (a,b))]
        r=plan_waves({"decisions":ds},{"dependencies":[]},{"foundation_readiness":{"project-vending":"ready"}})
        self.assertEqual([w["workload_ids"] for w in r["waves"]],[["A"],["B"]])
class CLIIntegration(unittest.TestCase):
    def run_cli(self,*args,expected=0,cwd=ROOT):
        r=subprocess.run([sys.executable,"-m","cloud_assessment",*args],cwd=cwd,capture_output=True,text=True)
        self.assertEqual(r.returncode,expected,r.stderr)
        return r.stdout
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            result=pathlib.Path(t)/"decisions.json"
            self.run_cli("assess","--input","fixtures/synthetic/portfolio.json","--target","gcp","--policy","policies/example.json","--output",str(result),expected=3)
            data=json.loads(result.read_text())
            self.assertEqual([d["status"] for d in data["decisions"]],["proposed","needs_evidence","proposed"])
            self.assertIn("fake-dc-dotnet",self.run_cli("report","--input",str(result)))
            self.assertEqual(json.loads(self.run_cli("compare-cost","--input","fixtures/synthetic/cost_scenarios.json"))["baseline_total"],"400.00")
            wave=json.loads(self.run_cli("plan-waves","--input","fixtures/synthetic/reviewed_decisions.json","--dependencies","fixtures/synthetic/dependencies.json","--constraints","fixtures/synthetic/plan_constraints.json"))
            self.assertEqual([w["workload_ids"] for w in wave["waves"]],[["fake-aws-db"],["fake-aws-web"]])
    def test_actual_skill_entrypoint_and_packaging(self):
        runner=ROOT/"skills/migration-assessment/scripts/run.py"
        proc=subprocess.run([sys.executable,str(runner),"--version"],capture_output=True,text=True,check=True)
        self.assertEqual(proc.stdout.strip(),"2.0.0")
        with tempfile.TemporaryDirectory() as t:
            dest=pathlib.Path(t)/"bundle"
            subprocess.run([sys.executable,str(ROOT/"tools/package_skills.py"),"--out",str(dest)],check=True,capture_output=True)
            for skill in ("migration-assessment","modernization-assessment","foundation-assessment","gcp-target-design"):
                run=dest/skill/"scripts/run.py"
                p=subprocess.run([sys.executable,str(run),"--version"],cwd=t,capture_output=True,text=True,check=True)
                self.assertEqual(p.stdout.strip(),"2.0.0")
            p=subprocess.run([sys.executable,str(dest/"migration-assessment/scripts/run.py"),"assess","--input",str(ROOT/"fixtures/synthetic/portfolio.json"),"--target","gcp","--policy",str(dest/"migration-assessment/lib/policies/example.json")],cwd=t,capture_output=True,text=True)
            self.assertEqual(p.returncode,3,p.stderr)
            self.assertEqual(json.loads(p.stdout)["decisions"][0]["status"],"proposed")
