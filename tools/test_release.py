import shutil

import pytest

import release


@pytest.fixture
def repo(tmp_path):
    for name in release.FILES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(release.ROOT / name, tmp_path / name)
    return tmp_path


def test_the_repo_versions_agree():
    assert release.VERSION.fullmatch(release.current())


def test_bump_writes_all_three(repo):
    assert release.bump("0.7.1", repo) == "0.7.1"
    assert set(release.versions(repo).values()) == {"0.7.1"}
    lock = (repo / "tray/uv.lock").read_text()
    assert lock.count('version = "0.7.1"') == 1, "only the app's own entry in the lock"


def test_bump_refuses_non_versions(repo):
    for bad in ("v0.2.0", "0.2.0; rm", "latest", "1"):
        with pytest.raises(ValueError):
            release.bump(bad, repo)


def test_tag_must_match(repo):
    release.bump("0.3.0", repo)
    assert release.check_tag("v0.3.0", repo) == "0.3.0"
    for tag in ("0.3.0", "v0.3.1", "v0.3.0-rc1", "release-0.3.0"):
        with pytest.raises(ValueError):
            release.check_tag(tag, repo)


def test_files_that_disagree_fail(repo):
    p = repo / "tray/agent_deck_tray/__init__.py"
    p.write_text(p.read_text().replace('__version__ = "', '__version__ = "9', 1))
    with pytest.raises(ValueError, match="differ"):
        release.current(repo)
