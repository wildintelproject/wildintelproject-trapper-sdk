"""``release.yml`` gives the shell no value it could read as a command (#247)."""
import shutil
import subprocess
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "release.yml"


def _jobs():
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def test_no_expression_inside_a_run_block():
    scripts = [step["run"] for job in _jobs().values() for step in job["steps"] if "run" in step]
    assert scripts and not [s for s in scripts if "${{" in s]


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("version, valid", [
    ("0.2.0", True), ("0.0.0.dev0", True), ("1.0.0rc1", True), ("1.0.post2", True),
    ("", False), ("v0.2.0", False), ("1.0; touch pwned", False), ("$(touch pwned)", False),
    ("1.0\nother=1", False), ("`touch pwned`", False),
])
@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_the_version_is_checked(tmp_path, event, version, valid):
    script = next(s["run"] for s in _jobs()["build"]["steps"] if s.get("id") == "ver")
    env = {"PATH": "/usr/bin:/bin", "GITHUB_EVENT_NAME": event, "GITHUB_OUTPUT": str(tmp_path / "out"),
           "GITHUB_REF_NAME": f"v{version}", "INPUT_VERSION": version}
    done = subprocess.run(["bash", "-e", "-c", script], env=env, cwd=tmp_path, capture_output=True, text=True)
    written = (tmp_path / "out").read_text() if (tmp_path / "out").exists() else ""

    assert not (tmp_path / "pwned").exists()
    assert (done.returncode == 0) is valid, done.stdout + done.stderr
    assert written == (f"version={version}\n" if valid else "")
