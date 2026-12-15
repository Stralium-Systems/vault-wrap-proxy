"""Exercise the privileged release script with a fake GitHub API only."""

import base64
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
import yaml

TARGET = "a" * 40
WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/release-tag.yml"


@pytest.fixture
def release_run(monkeypatch, tmp_path):
    script = yaml.safe_load(WORKFLOW.read_text())["jobs"]["tag"]["steps"][0]["run"]
    values = {
        "TARGET_COMMIT": TARGET,
        "RELEASE_TAG": "v1.0.1",
        "GITHUB_EVENT_NAME": "workflow_run",
        "GITHUB_REPOSITORY": "example/proxy",
        "GITHUB_API_URL": "https://github.invalid",
        "GH_TOKEN": "synthetic-test-only",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)

    def run(
        *,
        ci="success",
        branch="main",
        comparison="identical",
        app_version="1.0.1",
        changelog="## 1.0.1 — 2026-12-15\n\n- Example fix.\n\n## 1.0.0\n\n- Old release.\n",
        existing_tag=None,
        existing_release=False,
    ):
        writes = []
        sources = {
            "helm/vault-wrap-proxy/Chart.yaml": 'appVersion: "1.0.1"\n',
            "app/main.py": f'    version="{app_version}",\n',
            "CHANGELOG.md": changelog,
        }

        def fake_open(request, timeout):
            assert timeout == 30
            path = request.full_url.removeprefix(
                "https://github.invalid/repos/example/proxy/"
            )
            if request.data is not None:
                payload = json.loads(request.data)
                writes.append((path, payload))
                if path == "git/refs":
                    result = {"object": {"sha": payload["sha"]}}
                elif path == "releases":
                    result = {"html_url": "https://github.invalid/release/v1.0.1"}
                else:
                    raise AssertionError(f"Unexpected write: {path}")
            elif path.startswith("compare/"):
                result = {"status": comparison}
            elif path.startswith("contents/"):
                filename = path.removeprefix("contents/").split("?", 1)[0]
                result = {
                    "content": base64.b64encode(sources[filename].encode()).decode()
                }
            elif path.startswith("actions/workflows/test.yml/runs?"):
                result = {
                    "workflow_runs": [
                        {
                            "status": "completed",
                            "conclusion": ci,
                            "head_sha": TARGET,
                            "head_branch": branch,
                            "event": "push",
                        }
                    ]
                }
            elif path == "releases/tags/v1.0.1" and existing_release:
                result = {"html_url": "https://github.invalid/release/v1.0.1"}
            elif path == "git/ref/tags/v1.0.1" and existing_tag:
                result = {"object": {"type": "commit", "sha": existing_tag}}
            elif path in ("releases/tags/v1.0.1", "git/ref/tags/v1.0.1"):
                raise HTTPError(request.full_url, 404, "Not found", {}, None)
            else:
                raise AssertionError(f"Unexpected read: {path}")
            return io.BytesIO(json.dumps(result).encode())

        with patch("urllib.request.urlopen", fake_open):
            try:
                exec(compile(script, str(WORKFLOW), "exec"), {})
            except SystemExit as error:
                assert not writes, "Invalid release inputs must not create anything"
                return str(error), writes
        return None, writes

    return run


def test_publishes_exact_tested_commit_and_only_current_changelog(release_run):
    error, writes = release_run()
    assert error is None
    assert writes[0] == ("git/refs", {"ref": "refs/tags/v1.0.1", "sha": TARGET})
    assert writes[1] == (
        "releases",
        {
            "tag_name": "v1.0.1",
            "target_commitish": TARGET,
            "name": "v1.0.1",
            "body": "- Example fix.",
            "draft": False,
            "prerelease": False,
            "make_latest": "true",
        },
    )
    assert len(writes) == 2


@pytest.mark.parametrize(
    "options,reason",
    [
        ({"ci": "failure"}, "Tests workflow"),
        ({"branch": "untrusted-branch"}, "Tests workflow"),
        ({"comparison": "diverged"}, "main's history"),
        ({"app_version": "1.0.0"}, "application version"),
        ({"existing_tag": "b" * 40}, "refusing to move"),
        ({"changelog": "## 1.0.0\n\n- Old release.\n"}, "changelog section"),
    ],
)
def test_invalid_release_is_rejected_without_writes(release_run, options, reason):
    error, writes = release_run(**options)
    assert reason in error
    assert writes == []


def test_auto_run_preserves_already_published_version(release_run):
    assert release_run(existing_release=True) == (None, [])


def test_manual_retry_reuses_matching_tag_without_overwriting_it(
    release_run, monkeypatch
):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    error, writes = release_run(existing_tag=TARGET)
    assert error is None
    assert [path for path, _ in writes] == ["releases"]
