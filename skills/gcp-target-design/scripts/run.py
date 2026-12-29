"""Run the shared CLI from a repository symlink or self-contained skill package."""
from pathlib import Path
import sys
here=Path(__file__).resolve()
for candidate in (here.parents[1]/"lib",here.parents[3]):
    if (candidate/"cloud_assessment"/"__init__.py").is_file():
        sys.path.insert(0,str(candidate))
        from cloud_assessment.cli import main
        raise SystemExit(main())
raise SystemExit("Shared assessment runtime missing; clone and symlink the repository or use tools/package_skills.py")
