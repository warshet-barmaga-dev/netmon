from tools.push_config import load_commands, apply

def test_placeholders_and_wrapper_lines():
    cmds, secrets = load_commands("conf t\n# c\nusername a secret <PASS>\nend\nwrite memory\n", lambda n: "s3c")
    assert cmds == ["username a secret s3c"] and secrets == ["s3c"]

class Conn:
    saved = False
    def __init__(self, fail): self.fail = fail
    def send_config_set(self, cmds, error_pattern):
        if self.fail: raise ValueError("% Invalid")
        return " ".join(cmds)
    def save_config(self): self.saved = True

def test_saves_only_on_success_and_masks():
    good, bad = Conn(False), Conn(True)
    assert apply(good, ["secret s3c"], ["s3c"]) == "secret ****" and good.saved
    try: apply(bad, ["x"], [])
    except ValueError: pass
    assert not bad.saved
