"""Check the DevTools fleet template without contacting GitHub."""

import runpy
from pathlib import Path

import pytest
import yaml


RENDER = Path(__file__).resolve().parents[1] / "config/fullsend/render.py"
VALUES = {
    "FULLSEND_INFERENCE_AUTH": "vertex-wif",
    "FULLSEND_GCP_REGION": "global",
    "FULLSEND_CODER_MODEL": "anthropic-vertex/example",
    "FULLSEND_REVIEW_MODEL": "google-vertex/example",
    "FULLSEND_CODER_ENABLED": "false",
    "FULLSEND_REVIEW_ENABLED": "true",
}


def test_render(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep model choices and enablement independent."""
    for key, value in VALUES.items():
        monkeypatch.setenv(key, value)
    runpy.run_path(str(RENDER), run_name="__main__")
    manifest = yaml.safe_load(capsys.readouterr().out)
    defaults = manifest["defaults"]
    vscode = next(
        repo
        for repo in manifest["github"]["repos"]
        if repo["name"] == "ansible/vscode-ansible"
    )
    fix = next(agent for agent in vscode["config"]["agents"] if agent["name"] == "fix")
    assert fix["enabled"] is True
    assert fix["harness"]["validation_loop"] == {"max_iterations": 1}
    assert "/harness/fix.yaml#sha256=" in fix["source"]
    assert defaults["inference"]["auth"] == VALUES["FULLSEND_INFERENCE_AUTH"]
    config = defaults["config"]
    assert config["kill_switch"] is True
    assert config["inference"]["region"] == VALUES["FULLSEND_GCP_REGION"]
    agents = {agent["name"]: agent for agent in config["agents"]}
    assert agents["fix"]["enabled"] is False
    assert agents["code"]["enabled"] is False
    assert agents["review"]["enabled"] is True
    assert agents["code"]["model"] == VALUES["FULLSEND_CODER_MODEL"]
    assert agents["review"]["model"] == VALUES["FULLSEND_REVIEW_MODEL"]


@pytest.mark.parametrize(
    ("name", "invalid"),
    (
        ("FULLSEND_INFERENCE_AUTH", "api-key"),
        ("FULLSEND_GCP_REGION", ""),
        ("FULLSEND_CODER_MODEL", "google-vertex/example\nextra: true"),
        ("FULLSEND_REVIEW_ENABLED", "yes"),
    ),
)
def test_invalid(monkeypatch: pytest.MonkeyPatch, name: str, invalid: str) -> None:
    """Reject unsafe substitutions before rendering."""
    for key, value in VALUES.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv(name, invalid)
    with pytest.raises(SystemExit, match=name):
        runpy.run_path(str(RENDER), run_name="__main__")
