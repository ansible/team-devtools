"""Verify the read-only workflow and run its offline authorization scenarios."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/fullsend"
WORKFLOW = ROOT / ".github/workflows/fullsend-authorize.yml"


def test_policy() -> None:
    """Keep repository membership and role switches consistent."""
    policy = json.loads((CONFIG / "policy.json").read_text())
    manifest = yaml.safe_load((CONFIG / "repos.yaml.in").read_text())
    assert policy["version"] == 1
    assert isinstance(policy["paused"], bool)
    rules = policy["repositories"]
    assert set(rules) == {repo["name"] for repo in manifest["github"]["repos"]}
    assert len({rule["id"] for rule in rules.values()}) == len(rules)
    for rule in rules.values():
        assert isinstance(rule["id"], int)
        assert rule["id"] > 0
        assert set(rule) == {"id", "code", "review", "fix", "fork_comments"}
        for key in ("code", "review", "fix", "fork_comments"):
            assert isinstance(rule[key], bool)


def test_authorization() -> None:
    """Enforce the permissions boundary and execute the exact workflow script."""
    workflow = yaml.safe_load(WORKFLOW.read_text())
    assert workflow["permissions"] == {
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
    }
    assert set(workflow["jobs"]) == {"authorize"}
    job = workflow["jobs"]["authorize"]
    assert "permissions" not in job
    assert "vars.FULLSEND_ENABLED == 'true'" in job["if"]
    (step,) = job["steps"]
    assert step["uses"].startswith("actions/github-script@")
    assert set(job["outputs"]) == {"mode", "head_sha"}
    bindings = {
        "ENABLED": "FULLSEND_ENABLED",
        "CODE_ENABLED": "FULLSEND_CODER_ENABLED",
        "REVIEW_ENABLED": "FULLSEND_REVIEW_ENABLED",
        "FIX_ENABLED": "FULLSEND_FIX_ENABLED",
        "FIX_MODEL": "FIX_FULLSEND_MODEL",
        "CODE_MODEL": "CODE_FULLSEND_MODEL",
        "REVIEW_MODEL": "REVIEW_FULLSEND_MODEL",
        "REGION": "FULLSEND_GCP_REGION",
    }
    assert step["env"] == {
        key: "${{ vars." + value + " }}" for key, value in bindings.items()
    }
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to exercise GitHub Script workflows")
    subprocess.run(
        [node, str(ROOT / "test/fixtures/fullsend-authorize.cjs")],
        input=step["with"]["script"],
        text=True,
        check=True,
    )
