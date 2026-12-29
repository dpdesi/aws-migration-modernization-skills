"""Create self-contained skill directories for review/installation; no host changes."""
import argparse
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parent.parent
SKILLS=("migration-assessment","modernization-assessment","foundation-assessment","gcp-target-design")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT/"dist"/"v2-skills")
    args=p.parse_args()
    dest=args.out.resolve()
    if dest.exists() and any(dest.iterdir()):
        p.error("output directory must be absent or empty")
    dest.mkdir(parents=True,exist_ok=True)
    for name in SKILLS:
        d=dest/name
        shutil.copytree(ROOT/"skills"/name,d,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        lib=d/"lib";lib.mkdir()
        for path in ("cloud_assessment","schemas","policies","references/v2"):
            shutil.copytree(ROOT/path,lib/path,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        with zipfile.ZipFile(dest/(name+".zip"),"w",zipfile.ZIP_DEFLATED) as z:
            for f in sorted(d.rglob("*")):
                if f.is_file():z.write(f,f.relative_to(dest))
    print(f"Packaged {len(SKILLS)} skill directories and zip archives at {dest}")
if __name__=="__main__":main()
