import json

from agent_deck_tray import updates


def test_strict_versions_only():
    assert updates.strict_version("v0.2.0") == "0.2.0"
    assert updates.strict_version("0.10.3") == "0.10.3"
    for bad in ("", None, "latest", "0.2.0; rm -rf ~", "v1", "1.2.3.4.5"):
        assert updates.strict_version(bad) is None


def test_is_newer():
    assert updates.is_newer("0.2.0", "0.1.9")
    assert updates.is_newer("0.10.0", "0.9.0")
    assert not updates.is_newer("0.1.0", "0.1.0")
    assert not updates.is_newer(None, "0.1.0")


def test_check_caches_a_day_and_keeps_old_answer_on_failure(tmp_path):
    cache = tmp_path / "updates.json"
    calls = []

    def fetch(repo):
        calls.append(repo)
        return "0.2.0"

    r = updates.check(cache, fetch=fetch, now=lambda: 1000.0)
    assert r == {"latest": "0.2.0", "checked_at": 1000.0} and calls == [updates.REPO]
    updates.check(cache, fetch=fetch, now=lambda: 1000.0 + 3600)
    assert len(calls) == 1, "checked at most once a day"
    r = updates.check(cache, fetch=lambda repo: None, now=lambda: 1000.0 + 2 * 86400)
    assert r["latest"] == "0.2.0", "a failed request keeps what we knew"
    assert json.loads(cache.read_text())["latest"] == "0.2.0"


def test_latest_release_is_an_anonymous_request(monkeypatch):
    seen = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"tag_name": "v1.2.3"}'

    def urlopen(req, timeout):
        seen.append(req)
        return Resp()

    def no_subprocess(*a, **kw):
        raise AssertionError("the update check must not run gh or anything else")

    monkeypatch.setattr(updates.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(updates.subprocess, "run", no_subprocess)
    assert updates.latest_release(updates.REPO) == "1.2.3"
    assert seen[0].full_url.endswith("/repos/3sztof/agent-deck-pico/releases/latest")
    assert not seen[0].has_header("Authorization")


def test_no_release_yet_means_no_update(tmp_path):
    r = updates.check(tmp_path / "u.json", fetch=lambda repo: None, now=lambda: 5.0)
    assert updates.available(r, "0.1.0") is None


def test_update_command_installs_that_tag_from_github():
    cmd = updates.update_command("0.2.0")
    assert cmd[:3] == ["uv", "tool", "install"] and "--force" in cmd
    assert any("github.com/3sztof/agent-deck-pico" in a and "@v0.2.0" in a
               and "subdirectory=tray" in a for a in cmd)
    try:
        updates.update_command("0.2.0 && echo pwned")
    except ValueError:
        pass
    else:
        raise AssertionError("a non-version must never reach the command line")
