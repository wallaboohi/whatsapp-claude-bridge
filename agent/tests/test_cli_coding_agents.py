"""Owner 23.11: Aider, Cline and Crush answer as hosted CLIs. Aider's banner and token lines are cut, Cline's JSON event
stream gives its last answer, extra env reaches the CLI, and an npm shim whose script has no extension still runs on node."""
import json

from test_agent import agent  # noqa: F401


def _run(mod, monkeypatch, cli, stdout, model=None):
    seen = {}

    def fake_run(cmd, chat, **kw):
        seen["cmd"], seen["env"], seen["input"] = cmd, kw.get("env") or {}, kw.get("input")
        return type("R", (), {"returncode": 0, "stdout": stdout, "stderr": ""})()
    monkeypatch.setattr(mod, "_run_tracked", fake_run)
    monkeypatch.setattr(mod.shutil, "which", lambda b: "C:/bin/" + b + ".exe")
    monkeypatch.setattr(mod, "_note_answer", lambda *a: None)
    mod._ctx.probe = True
    try:
        r = mod._run_cli_core("x", {"kind": "cli", "cli": cli}, "שאלה\nשורה שנייה", model, "", None, None, 30)
    finally:
        mod._ctx.probe = False
    return r["result"], seen


def test_aider_answer_is_cut_from_its_banner(agent, monkeypatch):
    mod, _ = agent
    p = json.load(open(mod.os.path.join(mod.HERE, "providers.json"), encoding="utf-8"))["aider"]["cli"]
    out = "Aider v0.86.2\nRepo-map: disabled\n\n\n--------------\n► **THINKING**\n\nחושב\n\n------------\n► **ANSWER**\n\nארבע\n\nTokens: 627 sent, 56 received."
    text, seen = _run(mod, monkeypatch, p, out)
    assert text == "ארבע"
    assert seen["env"].get("PYTHONUTF8") == "1"  # Aider crashed on Hebrew in cp1255 without it
    assert seen["cmd"][-2] == "--message" and "שאלה\nשורה שנייה" in seen["cmd"][-1]  # every line reaches the CLI
    plain = "Aider v0.86.2\nRepo-map: disabled\n\nתשובה רגילה\n\nTokens: 1 sent"
    assert _run(mod, monkeypatch, p, plain)[0] == "תשובה רגילה"


def test_cline_json_stream_gives_the_last_answer_and_a_positional_prompt(agent, monkeypatch):
    mod, _ = agent
    p = json.load(open(mod.os.path.join(mod.HERE, "providers.json"), encoding="utf-8"))["cline"]["cli"]
    out = "\n".join([json.dumps({"type": "agent_event"}), json.dumps({"type": "run_result", "text": "Submission recorded (verified): ארבע"}, ensure_ascii=False)])
    text, seen = _run(mod, monkeypatch, p, out)
    assert text == "ארבע"
    assert "שאלה" in seen["cmd"][-1] and "" not in seen["cmd"]  # "arg:" alone adds no empty flag


def test_npm_shim_without_a_script_extension_runs_on_node(agent, monkeypatch, tmp_path):
    mod, _ = agent
    (tmp_path / "node_modules" / "cline" / "bin").mkdir(parents=True)
    (tmp_path / "node_modules" / "cline" / "bin" / "cline").write_text("", encoding="utf-8")
    shim = tmp_path / "cline.cmd"
    shim.write_text('IF EXIST "%dp0%\\node.exe" (\n)\nendLocal & "%_prog%"  "%dp0%\\node_modules\\cline\\bin\\cline" %*\n', encoding="utf-8")
    monkeypatch.setattr(mod.shutil, "which", lambda b: "C:/node/node.exe" if b == "node" else None)
    cmd = mod.npm_direct(str(shim))
    assert cmd[0] == "C:/node/node.exe" and cmd[1].endswith("cline")


def test_kilo_answer_is_cut_from_its_mode_line(agent, monkeypatch):
    mod, _ = agent
    p = json.load(open(mod.os.path.join(mod.HERE, "providers.json"), encoding="utf-8"))["kilo_cli"]["cli"]
    text, seen = _run(mod, monkeypatch, p, "\n> code · kilo-auto/free\n\nעשר\nשורה שנייה")
    assert text == "עשר\nשורה שנייה" and "שאלה" in seen["cmd"][-1]
