"""Exercise trusted workflow boundaries without making GitHub API calls."""

import copy
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


def workflow(name: str) -> dict[str | bool, Any]:
    """Load trusted workflow definitions for script and permission tests."""
    value: dict[str | bool, Any] = yaml.safe_load(
        (ROOT / ".github/workflows" / name).read_text()
    )
    return value


def script(name: str, step: str) -> str:
    """Find an inline script by step ID."""
    job = next(iter(workflow(name)["jobs"].values()))
    value: str = next(s["with"]["script"] for s in job["steps"] if s.get("id") == step)
    return value


@pytest.fixture
def data() -> dict[str, Any]:
    """A fork run and its uniquely matching, current pull request."""
    return {
        "run": {
            "id": 12,
            "repository": {"full_name": "ansible/example"},
            "head_repository": {"full_name": "contributor/example"},
            "head_branch": "topic",
            "head_sha": SHA,
            "event": "pull_request",
            "status": "completed",
            "conclusion": "success",
            "path": ".github/workflows/ack.yml",
        },
        "pr": {
            "number": 4,
            "node_id": "PR_4",
            "state": "open",
            "base": {"repo": {"full_name": "ansible/example"}, "ref": "main"},
            "head": {
                "repo": {"full_name": "contributor/example"},
                "ref": "topic",
                "sha": SHA,
            },
            "title": "fix: example",
            "body": "",
            "labels": [],
            "user": {"login": "contributor", "type": "User"},
        },
        "env": {
            "EXPECTED_WORKFLOW": ".github/workflows/ack.yml",
            "EXTRA_LABEL_RULES": "[]",
        },
    }


def execute(source: str, data: dict[str, Any]) -> dict[str, Any]:
    """Execute workflow JavaScript with API methods replaced by test doubles."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to exercise GitHub Script workflows")
    result = subprocess.run(
        [node, str(ROOT / "test/fixtures/workflow-harness.cjs")],
        input=json.dumps({**data, "script": source}),
        text=True,
        capture_output=True,
        check=True,
    )
    value: dict[str, Any] = json.loads(result.stdout)
    return value


def test_ack_pr_accepts_docs_conventional_commit_title(data: dict[str, Any]) -> None:
    """A docs conventional title maps to the existing maintenance classification."""
    steps = workflow("ack-pr.yml")["jobs"]["ack"]["steps"]
    source = next(
        step["with"]["script"] for step in steps if "script" in step.get("with", {})
    )
    data["payload"] = {"pull_request": {"number": 4}}
    data["pr"]["title"] = "docs: explain conventional commit titles"
    result = execute(source, data)
    assert "error" not in result
    assert "failure" not in result


def test_fork_labels_and_optional_bot_token(data: dict[str, Any]) -> None:
    data["pr"]["user"] = {"login": "dependabot[bot]", "type": "Bot"}
    data["env"]["HAS_BOT_TOKEN"] = "true"  # noqa: S105 - presence flag, not a credential
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["mutations"] == [
        {
            "owner": "ansible",
            "repo": "example",
            "issue_number": 4,
            "labels": ["fix"],
        }
    ]
    assert result["outputs"]["eligible-bot"] is True
    assert result["outputs"]["head-sha"] == SHA
    assert result["outputs"]["has-bot-token"] is True


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("head_sha", "b" * 40),
        ("head_branch", "other"),
        ("head_repository", {"full_name": "attacker/example"}),
    ),
)
def test_stale_or_mismatched_run_never_writes(
    data: dict[str, Any],
    field: str,
    value: object,
) -> None:
    data["run"][field] = value
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["mutations"] == []
    assert result["outputs"] == {}


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("repository", {"full_name": "other/example"}),
        ("head_sha", "not-a-sha"),
        ("event", "push"),
        ("path", ".github/workflows/evil.yml"),
        ("status", "in_progress"),
        ("conclusion", "cancelled"),
    ),
)
def test_wrong_workflow_identity_fails_closed(
    data: dict[str, Any],
    field: str,
    value: object,
) -> None:
    data["run"][field] = value
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["error"]
    assert result["mutations"] == []


def test_ambiguous_closed_and_changed_prs_do_not_write(data: dict[str, Any]) -> None:
    source = script("ack-update.yml", "resolve")
    data["candidates"] = [data["pr"], copy.deepcopy(data["pr"])]
    assert execute(source, data)["mutations"] == []
    del data["candidates"]
    data["pr"]["state"] = "closed"
    assert execute(source, data)["outputs"] == {}
    data["pr"]["state"] = "open"
    data["fresh"] = copy.deepcopy(data["pr"])
    data["fresh"]["head"]["sha"] = "b" * 40
    assert execute(source, data)["outputs"] == {}


@pytest.mark.parametrize(
    "title",
    (
        "fix: $(touch /tmp/should-never-exist)",
        "feat(api)!: change",
        "[backport][stream] chore(deps): update",
    ),
)
def test_titles_are_data_and_checks_agree(data: dict[str, Any], title: str) -> None:
    data["pr"]["title"] = title
    data["payload"] = {"pull_request": {"number": 4}}
    check = workflow("ack-check.yml")["jobs"]["ack"]["steps"][0]["with"]["script"]
    assert not execute(check, data).get("failure")
    data["payload"] = {"workflow_run": {"id": 12}}
    assert execute(script("ack-update.yml", "resolve"), data)["mutations"]


def test_unclassified_and_merge_group_checks(data: dict[str, Any]) -> None:
    check = workflow("ack-check.yml")["jobs"]["ack"]["steps"][0]["with"]["script"]
    data["payload"] = {"pull_request": {"number": 4}}
    data["pr"]["title"] = "Unclassified change"
    assert execute(check, data)["failure"]
    data["pr"]["labels"] = [{"name": "chore"}]
    assert not execute(check, data).get("failure")
    data["payload"] = {"merge_group": {"head_sha": SHA}}
    assert not execute(check, data).get("failure")


def test_extra_rules_and_no_bot_impersonation(data: dict[str, Any]) -> None:
    data["env"]["EXTRA_LABEL_RULES"] = json.dumps(
        [
            {"label": "minor", "branch": ["^topic$"]},
        ]
    )
    data["pr"]["user"] = {"login": "renovate[bot]", "type": "User"}
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["mutations"][0]["labels"] == ["fix", "minor"]
    assert result["outputs"]["eligible-bot"] is False
    assert result["outputs"]["has-bot-token"] is False


def test_sonar_resolves_current_pr_without_artifacts(data: dict[str, Any]) -> None:
    result = execute(script("coverage.yml", "resolve"), data)
    assert result["outputs"]["ref"] == "refs/pull/4/head"
    assert result["outputs"]["sha"] == SHA
    data["run"]["head_sha"] = "b" * 40
    assert execute(script("coverage.yml", "resolve"), data)["outputs"] == {}


def test_sonar_only_accepts_successful_same_repo_runs(data: dict[str, Any]) -> None:
    source = script("coverage.yml", "resolve")
    data["run"].update(
        event="push",
        head_branch="main",
        head_repository={"full_name": "ansible/example"},
    )
    assert execute(source, data)["outputs"]["ref"] == SHA
    data["run"]["head_branch"] = "devel/topic"
    assert execute(source, data)["outputs"]["branch"] == "devel/topic"
    data["run"]["head_repository"] = {"full_name": "attacker/example"}
    assert execute(source, data)["error"]
    data["run"]["conclusion"] = "failure"
    assert execute(source, data)["error"]


def test_scanner_config_excludes_executable_properties(tmp_path: Path) -> None:
    settings = next(
        s
        for s in workflow("coverage.yml")["jobs"]["finalize"]["steps"]
        if s["name"] == "Stage trusted scanner settings"
    )["run"]
    (tmp_path / "sonar-project.properties").write_text(
        "sonar.sources=src/\nsonar.scanner.javaExePath=./evil\n"
        "sonar.host.url=https://attacker.invalid\nsonar.sca.enabled=true\n"
    )
    env = {
        **os.environ,
        "GITHUB_REPOSITORY": "ansible/example",
        "RUNNER_TEMP": str(tmp_path),
        "HEAD_SHA": SHA,
        "PR_NUMBER": "4",
        "PR_HEAD": "topic",
        "PR_BASE": "main",
    }
    subprocess.run([sys.executable, "-c", settings], cwd=tmp_path, env=env, check=True)
    result = (tmp_path / "sonar-trusted.properties").read_text()
    assert "sonar.javascript.lcov.reportPaths" not in result
    assert "sonar.sources=src/" in result
    assert "evil" not in result
    assert "attacker.invalid" not in result
    assert "sonar.sca.enabled=false" in result
    assert f"sonar.scm.revision={SHA}" in result


def test_privileged_ack_never_checks_out_or_downloads_pr_code() -> None:
    steps = workflow("ack-update.yml")["jobs"]["update"]["steps"]
    assert all("checkout" not in step.get("uses", "") for step in steps)
    assert all("download-artifact" not in step.get("uses", "") for step in steps)
    merge = next(
        step["run"] for step in steps if step["name"].startswith("Enable auto-merge")
    )
    assert '--match-head-commit "$HEAD_SHA"' in merge
    assert workflow("ack-check.yml")["permissions"] == {
        "contents": "read",
        "pull-requests": "read",
    }


@pytest.mark.parametrize(
    "event", ("schedule", "workflow_dispatch", "release", "merge_group")
)
def test_sonar_retains_trusted_source_events(data: dict[str, Any], event: str) -> None:
    data["run"].update(event=event, head_repository={"full_name": "ansible/example"})
    assert execute(script("coverage.yml", "resolve"), data)["outputs"]["sha"] == SHA


def test_workflow_path_with_ref_suffix(data: dict[str, Any]) -> None:
    data["run"]["path"] += "@main"
    assert execute(script("ack-update.yml", "resolve"), data)["mutations"]
    assert execute(script("coverage.yml", "resolve"), data)["outputs"]["sha"] == SHA


def test_issue_project_identity_comes_from_github_event(data: dict[str, Any]) -> None:
    data["payload"] = {"issue": {"node_id": "I_4"}}
    result = execute(script("ack-update.yml", "issue"), data)
    assert result["outputs"] == {"content-id": "I_4"}
    assert result["mutations"] == []


def test_failed_ack_never_mutates_or_authorizes_merge(data: dict[str, Any]) -> None:
    data["run"]["conclusion"] = "failure"
    data["pr"]["user"] = {"login": "dependabot[bot]", "type": "Bot"}
    data["env"]["HAS_BOT_TOKEN"] = "true"  # noqa: S105 - presence flag
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["error"]
    assert result["mutations"] == []
    assert result["outputs"] == {}


@pytest.mark.parametrize(
    "rules",
    (
        [{"label": "minor", "body": ["x" * 257]}],
        [{"label": "minor", "body": ["x"] * 61}],
        [{"label": "minor"}] * 21,
        [{"label": "minor", "body": "not-an-array"}],
        [{"label": "minor", "body": [3]}],
        [None],
        [{"label": "minor", "body": ["["]}],
        [{"label": "minor", "body": ["^(a+)+$"]}],
    ),
)
def test_extra_rules_fail_before_mutation(
    data: dict[str, Any], rules: list[object]
) -> None:
    data["pr"]["body"] = "a" * 30000 + "!"
    data["env"]["EXTRA_LABEL_RULES"] = json.dumps(rules)
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["error"]
    assert result["mutations"] == []
    assert result["outputs"] == {}


def test_classification_logic_is_identical_in_all_three_workflows() -> None:
    blocks = []
    for name in ("ack-pr.yml", "ack-check.yml", "ack-update.yml"):
        steps = next(iter(workflow(name)["jobs"].values()))["steps"]
        source = next(
            s["with"]["script"] for s in steps if "script" in s.get("with", {})
        )
        start = source.index("const required = ")
        end = source.index("\n}", start) + 2
        blocks.append(source[start:end])
    assert blocks[0] == blocks[1] == blocks[2]


def test_ambiguous_and_missing_coverage_identity_fail(
    data: dict[str, Any],
) -> None:
    data["candidates"] = [data["pr"], copy.deepcopy(data["pr"])]
    result = execute(script("coverage.yml", "resolve"), data)
    assert result["error"] == "Ambiguous current PR identity."
    assert result["outputs"] == {}
    data["candidates"] = []
    result = execute(script("coverage.yml", "resolve"), data)
    assert result["error"] == "No current PR matches this source run."
    assert result["outputs"] == {}


def test_legacy_merge_has_same_head_guard() -> None:
    steps = workflow("ack.yml")["jobs"]["ack"]["steps"]
    merge = next(s for s in steps if s.get("name", "").startswith("Enable auto-merge"))
    assert '--match-head-commit "$HEAD_SHA"' in merge["run"]
    assert merge["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"


def test_own_coverage_caller_uses_trusted_source_identity() -> None:
    caller = workflow("coverage-run.yml")
    job = caller["jobs"]["coverage"]
    assert caller[True]["workflow_run"]["workflows"] == ["test"]
    assert job["uses"] == "./.github/workflows/coverage.yml"
    assert job["with"]["source-workflow"] == ".github/workflows/test.yml"
    assert "inherit" not in job["secrets"]


@pytest.mark.parametrize(
    ("event", "conclusion", "allowed"),
    (
        ("workflow_run", "success", True),
        ("workflow_run", "failure", False),
        ("issues", "failure", True),
        ("pull_request", "success", False),
        ("workflow_dispatch", "success", False),
    ),
)
def test_ack_job_retains_the_callers_event_boundary(
    data: dict[str, Any], event: str, conclusion: str, *, allowed: bool
) -> None:
    condition = workflow("ack-update.yml")["jobs"]["update"]["if"]
    condition = condition.replace("github.event_name", "context.eventName").replace(
        "github.event.", "context.payload."
    )
    data["eventName"] = event
    data["payload"] = {
        "workflow_run": {"event": "pull_request", "conclusion": conclusion}
    }
    result = execute(f"core.setOutput('allowed', {condition});", data)
    assert result["outputs"]["allowed"] is allowed


@pytest.mark.parametrize("suffix", ("", "@main"))
def test_direct_ack_source_matches_the_production_default(
    data: dict[str, Any], suffix: str
) -> None:
    env = workflow("ack-update.yml")["jobs"]["update"]["steps"][0]["env"]
    match = re.fullmatch(
        r"\$\{\{ inputs\.source-workflow \|\| '([^']+)' \}\}",
        env["EXPECTED_WORKFLOW"],
    )
    assert match is not None
    assert match[1] == ".github/workflows/ack-pr.yml"
    data["env"]["EXPECTED_WORKFLOW"] = match[1]
    data["run"]["path"] = ".github/workflows/ack-pr.yml" + suffix
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["mutations"][0]["labels"] == ["fix"]
    data["run"]["path"] = ".github/workflows/ack.yml"
    result = execute(script("ack-update.yml", "resolve"), data)
    assert result["error"]
    assert result["mutations"] == []


@pytest.mark.parametrize(
    "login", ("dependabot[bot]", "pre-commit-ci[bot]", "renovate[bot]", "contributor")
)
@pytest.mark.parametrize("user_type", ("Bot", "User"))
def test_legacy_auto_merge_requires_a_supported_bot_type(
    data: dict[str, Any], login: str, user_type: str
) -> None:
    steps = workflow("ack.yml")["jobs"]["ack"]["steps"]
    merge = next(s for s in steps if s.get("name", "").startswith("Enable auto-merge"))
    condition = (
        merge["if"]
        .replace("env.BOT_PAT", "true")
        .replace("github.event.", "context.payload.")
    )
    data["payload"] = {"pull_request": {"user": {"login": login, "type": user_type}}}
    result = execute(f"core.setOutput('allowed', {condition});", data)
    assert result["outputs"]["allowed"] is (
        user_type == "Bot" and login != "contributor"
    )


@pytest.mark.parametrize("change", ("closed", "head", "branch", "repository"))
def test_pr_changed_during_coverage_resolution_fails(
    data: dict[str, Any], change: str
) -> None:
    data["fresh"] = copy.deepcopy(data["pr"])
    if change == "closed":
        data["fresh"]["state"] = "closed"
    elif change == "head":
        data["fresh"]["head"]["sha"] = "b" * 40
    elif change == "branch":
        data["fresh"]["head"]["ref"] = "other"
    else:
        data["fresh"]["head"]["repo"]["full_name"] = "other/example"
    result = execute(script("coverage.yml", "resolve"), data)
    assert result["error"] == "PR changed during coverage validation."
    assert result["outputs"] == {}


def test_only_direct_ack_entry_has_the_listener_display_name() -> None:
    names = [workflow(n)["name"] for n in ("ack-pr.yml", "ack-check.yml", "ack.yml")]
    assert names == ["ack", "ack check", "ack compatibility"]
    assert workflow("ack-update.yml")[True]["workflow_run"]["workflows"] == ["ack"]
    assert set(workflow("ack.yml")[True]) == {"workflow_call"}


@pytest.mark.parametrize("nested", (False, True))
def test_external_python_report_paths_are_concrete(
    tmp_path: Path, *, nested: bool
) -> None:
    source = next(
        step["run"]
        for step in workflow("coverage.yml")["jobs"]["finalize"]["steps"]
        if step["name"] == "Check for coverage reports"
    )
    try:
        reports = tmp_path / "sonar-coverage"
        report = (
            reports / "artifact" / "nested" / "coverage.xml"
            if nested
            else reports / "coverage.xml"
        )
        report.parent.mkdir(parents=True)
        report.write_text("<coverage/>")
        settings = tmp_path / "sonar-trusted.properties"
        settings.write_text("sonar.sources=src/\n")
        env = {**os.environ, "REPORTS": str(reports), "RUNNER_TEMP": str(tmp_path)}
        subprocess.run([sys.executable, "-c", source], env=env, check=True)
        properties = settings.read_text()
        assert f"sonar.python.coverage.reportPaths={report}\n" in properties
        assert "sonar.javascript.lcov.reportPaths" not in properties
        assert "**" not in properties
        assert report.is_file()
    finally:
        shutil.rmtree(tmp_path / "sonar-coverage", ignore_errors=True)


@pytest.mark.parametrize("mixed", (False, True))
def test_external_lcov_paths_are_concrete(tmp_path: Path, *, mixed: bool) -> None:
    source = next(
        step["run"]
        for step in workflow("coverage.yml")["jobs"]["finalize"]["steps"]
        if step["name"] == "Check for coverage reports"
    )
    checkout = tmp_path / "checkout"
    stale_report = checkout / "coverage-reports" / "python-coverage-stale.xml"
    stale_report.parent.mkdir(parents=True)
    stale_report.write_text("<coverage/>")
    reports = tmp_path / "sonar-coverage"
    reports.mkdir()
    nested = reports / "linux.zip" / "coverage" / "unit" / "lcov.info"
    nested.parent.mkdir(parents=True)
    nested.write_text("TN:\nSF:src/index.js\nDA:1,1\nend_of_record\n")
    direct = reports / "lcov.info"
    direct.write_text(nested.read_text())
    python_report = reports / "coverage.xml"
    if mixed:
        python_report.write_text("<coverage/>")
    settings = tmp_path / "sonar-trusted.properties"
    settings.write_text("sonar.sources=src/\n")
    env = {**os.environ, "REPORTS": str(reports), "RUNNER_TEMP": str(tmp_path)}
    subprocess.run([sys.executable, "-c", source], cwd=checkout, env=env, check=True)
    assert settings.read_text().splitlines() == [
        "sonar.sources=src/",
        f"sonar.python.coverage.reportPaths={python_report if mixed else ''}",
        f"sonar.javascript.lcov.reportPaths={direct},{nested}",
    ]


@pytest.mark.parametrize("unsafe", ("symlink", "newline", "comma"))
@pytest.mark.parametrize("filename", ("coverage.xml", "lcov.info"))
def test_external_report_paths_reject_unsafe_data(
    tmp_path: Path, unsafe: str, filename: str
) -> None:
    source = next(
        step["run"]
        for step in workflow("coverage.yml")["jobs"]["finalize"]["steps"]
        if step["name"] == "Check for coverage reports"
    )
    # Remove malicious filenames even when assertions fail: CI uploads tmp_path.
    try:
        reports = tmp_path / "sonar-coverage"
        reports.mkdir()
        if unsafe == "symlink":
            outside = tmp_path / "outside.xml"
            outside.write_text("<coverage/>")
            (reports / filename).symlink_to(outside)
        else:
            parent = reports / (
                "bad\nproperty=x" if unsafe == "newline" else "bad,path"
            )
            parent.mkdir()
            (parent / filename).write_text("<coverage/>")
        env = {**os.environ, "REPORTS": str(reports), "RUNNER_TEMP": str(tmp_path)}
        result = subprocess.run([sys.executable, "-c", source], env=env, check=False)
        assert result.returncode != 0
        assert not (tmp_path / "sonar-trusted.properties").exists()
    finally:
        shutil.rmtree(tmp_path / "sonar-coverage", ignore_errors=True)
