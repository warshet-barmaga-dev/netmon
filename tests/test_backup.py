import subprocess
from backup.backup import check, save

CFG = "! Last configuration change at {t}\nhostname sw1\n{extra}end\n"

def test_save_detects_real_changes_only(tmp_path):
    repo = tmp_path / "b"
    assert save(repo, "sw1", CFG.format(t="1pm", extra=""), "cisco") == "new"
    assert save(repo, "sw1", CFG.format(t="2pm", extra=""), "cisco") == "same"
    assert save(repo, "sw1", CFG.format(t="3pm", extra="vlan 5\n"), "cisco") == "changed"
    log = subprocess.run(["git", "-C", repo, "log", "--oneline"], capture_output=True, text=True).stdout
    assert len(log.splitlines()) == 2
    assert (repo.stat().st_mode & 0o077) == 0

def test_fortigate_encrypted_values_are_not_a_change(tmp_path):
    a = "config system global\nset password ENC aaa\nend\n"
    assert save(tmp_path / "b", "fg", a, "fortigate") == "new"
    assert save(tmp_path / "b", "fg", a.replace("aaa", "bbb"), "fortigate") == "same"

def test_check_rejects_partial_output():
    for bad, kind in [("% Invalid input", "cisco"), ("hostname x\n--More--", "cisco"), ("Unknown action", "fortigate")]:
        try:
            check(bad, kind)
        except RuntimeError:
            continue
        raise AssertionError(bad)
    check(CFG.format(t="1", extra=""), "cisco")
