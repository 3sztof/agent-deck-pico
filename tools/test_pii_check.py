import pii_check


def reasons(text, deny=()):
    return [why for _, why in pii_check.scan_text(text, list(deny))]


def test_home_paths_are_flagged_but_placeholders_are_not():
    assert reasons("open /Users/alice/projects/x")  # pii: allow (sample)
    assert reasons("cd /home/bob/src")  # pii: allow (sample)
    assert not reasons("mount at /home/vscode/.cache")
    assert not reasons("path like /Users/<name>/ or $HOME")


def test_emails_other_than_the_identity_are_flagged():
    assert reasons("contact alice@corp.example")  # pii: allow (sample)
    assert not reasons("author 3sztof@protonmail.com")
    assert not reasons("user@example.com placeholder")


def test_denylisted_words_match_whole_words_case_insensitive_and_are_not_echoed():
    out = reasons("Workspace Secretproject is busy", ["secretproject"])
    assert out and "secretproject" not in " ".join(out).lower()
    assert not reasons("secretprojects2 is a different word", ["secretproject"])


def test_reviewed_lines_can_opt_out():
    assert not reasons("see /Users/alice/x  # pii: allow")
