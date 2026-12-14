import json

import pytest
from hypothesis import assume, given, strategies as st

from maxwells_demon.adapters import (
    ADAPTERS, antigravity, claude, gemini, load_adapters, opencode, pi)
from maxwells_demon.model.agent import RETURN_CONTRACT, AgentDef
from maxwells_demon.model.mcp import McpConfig, McpServer
from maxwells_demon.model.skill import SkillDef


def _agent(name="reviewer", tier="strong", caps=("read", "shell")):
    return AgentDef(name=name, description="Reviews: a study.", tier=tier,
                    capabilities=list(caps), may_edit=["studies/**", "reviews/**"],
                    inputs="a study id", output="reviews/R.md", body="Body text.\n")


def _mcp(server="arxiv", tools=("search",)):
    return McpConfig(servers=[McpServer(name=server, command=["npx", "-y", "arx"], env=["KEY"],
                                        capabilities={"literature-search": list(tools)})])


def _skill():
    md = "---\nname: s\ndescription: Use when x.\nneeds:\n  a: null\n---\nSkill body.\n"
    return SkillDef(name="s", description="Use when x.", body="Skill body.\n",
                    files={"SKILL.md": md, "scripts/run.py": "print(1)\n"})


def _render(name, agents, skills=None, mcp=None):
    load_adapters()
    return ADAPTERS[name](None, agents, skills or {}, mcp or McpConfig())


def test_agent_file_front_matter():
    r = _render("claude-code", {"reviewer": _agent()})
    text = r.files[".claude/agents/reviewer.md"]
    assert text.startswith("---\n")
    assert "model: opus\n" in text
    assert "tools: Read, Grep, Glob, Bash, Skill\n" in text
    assert "name: reviewer\n" in text
    assert 'description: "Reviews: a study."\n' in text
    assert r.skills_dir == ".claude/skills"


def test_mcp_capability_maps_to_tool_names():
    a = _agent(caps=("read", "literature-search"))
    assert claude.tools_for(a, _mcp()) == ["Read", "Grep", "Glob", "mcp__arxiv__search"]
    other = _mcp("openalex", ("works", "authors"))
    assert claude.tools_for(a, other)[3:] == ["mcp__openalex__works", "mcp__openalex__authors"]
    r1 = _render("claude-code", {"r": a}, mcp=_mcp())
    r2 = _render("claude-code", {"r": a}, mcp=other)

    def body(t):
        return t.split("---\n", 2)[2]
    assert body(r1.files[".claude/agents/r.md"]) == body(r2.files[".claude/agents/r.md"])


def test_whole_server_uses_wildcard():
    a = _agent(caps=("literature-search",))
    assert claude.tools_for(a, _mcp(tools=())) == ["mcp__arxiv__*"]


def test_unprovided_capability_adds_no_tool():
    a = _agent(caps=("read", "literature-search"))
    assert claude.tools_for(a, McpConfig()) == ["Read", "Grep", "Glob"]


def test_footer_has_return_contract_and_role_trailer():
    text = _render("claude-code", {"reviewer": _agent()}).files[".claude/agents/reviewer.md"]
    footer = text.rstrip("\n").split("\n")[-4:]
    assert footer == ["May edit: studies/**, reviews/**", "Output: reviews/R.md",
                      RETURN_CONTRACT, "Commit with the trailer `Demon-Role: reviewer`."]


def test_return_contract_fields():
    """One line; numbers come back with their provenance, user questions under `Ask:`."""
    assert "\n" not in RETURN_CONTRACT
    fields = ["Done:", "File:", "Verdict:", "Numbers:", "Blockers:", "Ask:"]
    pos = [RETURN_CONTRACT.index(f) for f in fields]
    assert pos == sorted(pos)
    assert "[C-nnnn]" in RETURN_CONTRACT and "run ID" in RETURN_CONTRACT
    assert "10 lines" in RETURN_CONTRACT


def test_skill_scripts_copied():
    r = _render("claude-code", {}, {"s": _skill()})
    assert r.files[".claude/skills/s/scripts/run.py"] == "print(1)\n"
    assert r.files[".claude/skills/s/SKILL.md"] == (
        "---\nname: s\ndescription: Use when x.\n---\nSkill body.\n")


SETTINGS = {
    "permissions": {"allow": ["Bash(ls)"]},
    "model": "opus",
    "hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "my-lint"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": "demon hook stop"}]}],
    },
}


def test_merge_settings_preserves_user_keys():
    out = json.loads(claude.merge_settings(json.dumps(SETTINGS)))
    assert list(out)[:2] == ["permissions", "model"]
    assert out["permissions"] == SETTINGS["permissions"]
    pre = out["hooks"]["PreToolUse"]
    assert pre[0] == SETTINGS["hooks"]["PreToolUse"][0]
    assert pre[1] == {"matcher": claude.PRETOOL_MATCHER,
                      "hooks": [{"type": "command", "command": "demon hook pre-tool-use"}]}
    assert len(pre) == 2
    assert out["hooks"]["Stop"] == [{"hooks": [{"type": "command", "command": "demon hook stop"}]}]
    assert out["hooks"]["SessionStart"] == [
        {"hooks": [{"type": "command", "command": "demon hook session-start"}]}]


def test_merge_settings_keeps_user_hook_in_shared_group():
    s = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "demon hook stop"},
                                       {"type": "command", "command": "mine"}]}]}}
    out = json.loads(claude.merge_settings(json.dumps(s)))
    assert out["hooks"]["Stop"][0] == {"hooks": [{"type": "command", "command": "mine"}]}
    assert len(out["hooks"]["Stop"]) == 2


def test_merge_settings_from_nothing():
    out = claude.merge_settings(None)
    assert out.endswith("}\n") and set(json.loads(out)["hooks"]) == set(claude.HOOK_COMMANDS)


_json = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=5),
    lambda c: st.lists(c, max_size=3) | st.dictionaries(st.text(max_size=5), c, max_size=3),
    max_leaves=8)


@given(st.dictionaries(st.text(max_size=6), _json, max_size=4), st.booleans())
def test_merge_settings_idempotent(extra, with_hooks):
    if with_hooks:
        extra["hooks"] = {"Stop": [{"hooks": [{"type": "command", "command": "demon hook x"}]}]}
    try:
        once = claude.merge_settings(json.dumps(extra))
    except ValueError:  # a user's malformed `hooks` shape is refused, not rewritten
        assume("hooks" in extra)
        return
    assert claude.merge_settings(once) == once


@pytest.mark.parametrize("bad", ["{nope", "[]", ""])
def test_merge_settings_invalid_json_raises(bad):
    with pytest.raises(ValueError):
        claude.merge_settings(bad)


def test_mcp_json_env_uses_names_only():
    out = json.loads(claude.merge_mcp_json(None, _mcp(), []))
    assert out["mcpServers"]["arxiv"] == {"command": "npx", "args": ["-y", "arx"],
                                         "env": {"KEY": "${KEY}"}}
    http = McpConfig(servers=[McpServer(name="h", url="https://x/mcp", capabilities={"c": []})])
    assert json.loads(claude.merge_mcp_json(None, http, []))["mcpServers"]["h"] == {
        "type": "http", "url": "https://x/mcp"}


def test_mcp_json_keeps_user_server_and_removes_dropped_demon_server():
    existing = json.dumps({"other": 1, "mcpServers": {"mine": {"command": "x"},
                                                      "old": {"command": "y"}}})
    out = json.loads(claude.merge_mcp_json(existing, _mcp(), ["old"]))
    assert out["other"] == 1
    assert set(out["mcpServers"]) == {"mine", "arxiv"}


def test_mcp_json_name_collision_raises():
    existing = json.dumps({"mcpServers": {"arxiv": {"command": "x"}}})
    with pytest.raises(ValueError, match="arxiv"):
        claude.merge_mcp_json(existing, _mcp(), [])
    claude.merge_mcp_json(existing, _mcp(), ["arxiv"])


def test_mcp_json_none_when_nothing_and_invalid_raises():
    assert claude.merge_mcp_json(None, McpConfig(), []) is None
    with pytest.raises(ValueError):
        claude.merge_mcp_json("{bad", _mcp(), [])


def test_generic_emits_roles_as_skills_and_notes():
    r = _render("generic", {"reviewer": _agent()}, {"s": _skill()}, _mcp())
    assert r.skills_dir == ".agents/skills"
    assert ".agents/skills/s/scripts/run.py" in r.files
    role = r.files[".agents/skills/role-reviewer/SKILL.md"]
    assert "name: role-reviewer\n" in role
    assert "Use when acting as the reviewer role: Reviews: a study." in role
    assert role.rstrip("\n").endswith("Commit with the trailer `Demon-Role: reviewer`.")
    assert r.notes == ["arxiv: configure by hand: npx -y arx; env KEY; capabilities literature-search"]


def test_mcp_json_untouched_when_nothing_demon_and_no_servers_key():
    assert claude.merge_mcp_json('{"other": 1}\n', McpConfig(), []) is None


def test_mcp_json_drops_owned_server_with_no_demon_servers_left():
    existing = json.dumps({"mcpServers": {"old": {"command": "x"}, "mine": {"command": "y"}}})
    out = json.loads(claude.merge_mcp_json(existing, McpConfig(), ["old"]))
    assert out["mcpServers"] == {"mine": {"command": "y"}}


def test_merges_keep_non_ascii_verbatim():
    existing = '{"note": "Schrödinger — π"}'
    assert "Schrödinger — π" in claude.merge_settings(existing)
    assert "Schrödinger — π" in claude.merge_mcp_json(existing, _mcp(), [])


def test_every_agent_may_use_skills():
    """Claude Code docs: a `tools` allowlist without `Skill` blocks skill invocation."""
    for caps in (("read",), ("literature-search",), ()):
        r = _render("claude-code", {"r": _agent(caps=caps)}, mcp=_mcp())
        line = next(ln for ln in r.files[".claude/agents/r.md"].splitlines()
                    if ln.startswith("tools:"))
        assert line.split(": ", 1)[1].split(", ")[-1] == "Skill"


def test_footer_points_at_skills_dir():
    text = _render("claude-code", {"reviewer": _agent()}).files[".claude/agents/reviewer.md"]
    assert "\nSkills: .claude/skills/<name>/SKILL.md\n" in text
    g = _render("generic", {"reviewer": _agent()}).files[".agents/skills/role-reviewer/SKILL.md"]
    assert "\nSkills: .agents/skills/<name>/SKILL.md\n" in g


def _shipped_agents():
    return {"reviewer": _agent(), "researcher": _agent("researcher")}


@pytest.mark.parametrize("name,skills_dir", [("gemini-cli", ".gemini/skills"),
                                             ("antigravity", ".agents/skills")])
def test_google_harness_skills_and_roles(name, skills_dir):
    r = _render(name, _shipped_agents(), {"s": _skill()})
    assert r.skills_dir == skills_dir
    assert f"{skills_dir}/s/SKILL.md" in r.files
    assert r.files[f"{skills_dir}/s/scripts/run.py"] == "print(1)\n"
    for role in ("reviewer", "researcher"):
        text = r.files[f"{skills_dir}/role-{role}/SKILL.md"]
        assert f"name: role-{role}\n" in text and "Body text." in text
    assert not any(p.startswith((".claude/", ".gemini/agents", ".agents/agents")) for p in r.files)


def test_gemini_mcp_in_settings_not_adapter_files():
    r = _render("gemini-cli", {}, mcp=_mcp())
    assert not any(p.endswith("settings.json") for p in r.files)
    out = json.loads(gemini.merge_settings(None, _mcp(), []))
    assert out["mcpServers"]["arxiv"] == {"command": "npx", "args": ["-y", "arx"],
                                          "env": {"KEY": "${KEY}"}}
    assert out["context"]["fileName"] == ["GEMINI.md", "AGENTS.md"]
    assert "hooks" not in out


def test_gemini_remote_server_uses_httpurl():
    mcp = McpConfig(servers=[McpServer(name="web", url="https://x.example/mcp",
                                       capabilities={"web": []})])
    out = json.loads(gemini.merge_settings(None, mcp, []))
    assert out["mcpServers"]["web"] == {"httpUrl": "https://x.example/mcp"}


def test_gemini_settings_keep_user_keys_and_filenames():
    user = json.dumps({"theme": "x", "context": {"fileName": ["CONTEXT.md"]},
                       "mcpServers": {"mine": {"command": "m"}}})
    out = json.loads(gemini.merge_settings(user, _mcp(), []))
    assert out["theme"] == "x" and "mine" in out["mcpServers"]
    assert out["context"]["fileName"] == ["CONTEXT.md", "AGENTS.md"]
    again = json.loads(gemini.merge_settings(json.dumps(out), _mcp(), ["arxiv"]))
    assert again == out
    stripped = json.loads(gemini.strip_settings(json.dumps(out), ["arxiv"]))
    assert "arxiv" not in stripped["mcpServers"] and "mine" in stripped["mcpServers"]


def test_gemini_settings_name_clash_is_an_error():
    with pytest.raises(ValueError, match="not demon's"):
        gemini.merge_settings(json.dumps({"mcpServers": {"arxiv": {}}}), _mcp(), [])


def test_antigravity_mcp_file_and_env_servers_in_notes():
    r = _render("antigravity", {}, mcp=_mcp())
    assert ".agents/mcp_config.json" not in r.files
    assert any("arxiv" in n and "KEY" in n for n in r.notes)
    mcp = McpConfig(servers=[
        McpServer(name="local", command=["tool", "--x"], capabilities={"a": []}),
        McpServer(name="web", url="https://x.example/mcp", capabilities={"b": []}),
        _mcp().servers[0]])
    out = json.loads(antigravity.merge_mcp(None, mcp, []))
    assert out["mcpServers"] == {"local": {"command": "tool", "args": ["--x"]},
                                 "web": {"serverUrl": "https://x.example/mcp"}}


OC_SCHEMA = "https://opencode.ai/config.json"


def _web():
    return McpServer(name="web", url="https://x.example/mcp", capabilities={"b": []})


@pytest.mark.parametrize("name,skills_dir", [("opencode", ".opencode/skills"), ("pi", ".pi/skills")])
def test_opencode_pi_skills_and_roles(name, skills_dir):
    r = _render(name, _shipped_agents(), {"s": _skill()})
    assert r.skills_dir == skills_dir
    assert r.files[f"{skills_dir}/s/scripts/run.py"] == "print(1)\n"
    for role in ("reviewer", "researcher"):
        text = r.files[f"{skills_dir}/role-{role}/SKILL.md"]
        assert f"name: role-{role}\n" in text and "Body text." in text
    assert not any(p.startswith((".claude/", ".opencode/agents", ".pi/agents")) for p in r.files)
    assert not any(p.endswith(("opencode.json", "mcp.json")) for p in r.files)


def test_opencode_merge_v2_shape_and_env_syntax():
    mcp = McpConfig(servers=[_mcp().servers[0], _web()])
    text, notes = opencode.merge_config(None, False, mcp, [])
    out = json.loads(text)
    assert notes == [] and out["$schema"] == OC_SCHEMA
    assert out["mcp"]["servers"] == {
        "arxiv": {"type": "local", "command": ["npx", "-y", "arx"],
                  "environment": {"KEY": "{env:KEY}"}},
        "web": {"type": "remote", "url": "https://x.example/mcp"}}
    assert "hooks" not in out


def test_opencode_merge_keeps_user_content_and_schema():
    user = json.dumps({"$schema": "mine", "theme": "x",
                       "mcp": {"servers": {"mine": {"type": "local", "command": ["m"]}}}})
    out = json.loads(opencode.merge_config(user, False, _mcp(), [])[0])
    assert out["$schema"] == "mine" and out["theme"] == "x"
    assert set(out["mcp"]["servers"]) == {"mine", "arxiv"}
    again = opencode.merge_config(json.dumps(out), False, _mcp(), ["arxiv"])[0]
    assert json.loads(again) == out


def test_opencode_name_clash_is_an_error():
    user = json.dumps({"mcp": {"servers": {"arxiv": {"type": "remote", "url": "u"}}}})
    with pytest.raises(ValueError, match="not demon's"):
        opencode.merge_config(user, False, _mcp(), [])


def test_opencode_drop_removes_only_demons_servers():
    user = json.dumps({"theme": "x", "mcp": {"servers": {"mine": {"type": "remote", "url": "u"}}}})
    merged = opencode.merge_config(user, False, _mcp(), [])[0]
    out = json.loads(opencode.merge_config(merged, False, McpConfig(), ["arxiv"])[0])
    assert out["mcp"]["servers"] == {"mine": {"type": "remote", "url": "u"}}
    only = opencode.merge_config(None, False, _mcp(), [])[0]
    gone = json.loads(opencode.merge_config(only, False, McpConfig(), ["arxiv"])[0])
    assert gone == {"$schema": OC_SCHEMA}


def test_opencode_nothing_to_do_leaves_file_alone():
    assert opencode.merge_config(None, False, McpConfig(), []) == (None, [])
    assert opencode.merge_config(None, False, McpConfig(), ["arxiv"]) == (None, [])
    user = json.dumps({"theme": "x"})
    assert opencode.merge_config(user, False, McpConfig(), []) == (None, [])


def test_opencode_v1_flat_mcp_is_not_rewritten():
    v1 = json.dumps({"mcp": {"old": {"type": "local", "command": ["o"]}}})
    text, notes = opencode.merge_config(v1, False, _mcp(), [])
    assert text is None
    assert len(notes) == 1 and "arxiv" in notes[0] and "V1" in notes[0] and "opencode.json" in notes[0]
    assert opencode.merge_config(v1, False, McpConfig(), ["arxiv"]) == (None, [])


def test_opencode_jsonc_only_is_not_edited():
    text, notes = opencode.merge_config(None, True, _mcp(), [])
    assert text is None and len(notes) == 1 and "opencode.jsonc" in notes[0] and "arxiv" in notes[0]
    assert opencode.merge_config(None, True, McpConfig(), []) == (None, [])


def test_opencode_bad_shapes_are_errors():
    with pytest.raises(ValueError, match="'mcp' is not an object"):
        opencode.merge_config(json.dumps({"mcp": []}), False, _mcp(), [])
    with pytest.raises(ValueError, match="not valid JSON"):
        opencode.merge_config("{", False, _mcp(), [])


def test_pi_mcp_entries_and_merge():
    mcp = McpConfig(servers=[_mcp().servers[0], _web()])
    out = json.loads(pi.merge_mcp(None, mcp, []))
    assert out["mcpServers"] == {"arxiv": {"command": "npx", "args": ["-y", "arx"],
                                           "env": {"KEY": "${KEY}"}},
                                 "web": {"url": "https://x.example/mcp"}}
    user = json.dumps({"mcpServers": {"mine": {"command": "m"}}, "other": 1})
    merged = pi.merge_mcp(user, _mcp(), [])
    assert json.loads(merged)["other"] == 1 and "mine" in json.loads(merged)["mcpServers"]
    stripped = json.loads(pi.strip_mcp(merged, ["arxiv"]))
    assert stripped == {"mcpServers": {"mine": {"command": "m"}}, "other": 1}
    assert json.loads(pi.strip_mcp(pi.merge_mcp(None, _mcp(), []), ["arxiv"])) == {}
    with pytest.raises(ValueError, match="not demon's"):
        pi.merge_mcp(json.dumps({"mcpServers": {"arxiv": {}}}), _mcp(), [])


def test_pi_trust_note():
    r = _render("pi", {})
    assert ("pi: trust this project (answer the prompt or run /trust) so it loads "
            ".pi/skills and .pi/mcp.json") in r.notes
    assert not [n for n in _render("opencode", {}).notes if "trust" in n]


_PI_NAME = r"^[a-z0-9]+(-[a-z0-9]+)*$"


def test_pi_skill_names_and_descriptions_meet_limits():
    import re
    from maxwells_demon.resources import load_agents, load_skills
    r = _render("pi", load_agents(), load_skills())
    names = set()
    for path, text in r.files.items():
        if not path.endswith("/SKILL.md"):
            continue
        meta = text.split("---\n")[1]
        name = re.search(r"^name: (.*)$", meta, re.M).group(1).strip().strip("'\"")
        desc = text.split("description:", 1)[1].split("\n---\n", 1)[0]
        assert path == f".pi/skills/{name}/SKILL.md"
        assert re.match(_PI_NAME, name) and len(name) <= 64, name
        assert 0 < len(desc.strip()) <= 1024, (name, len(desc))
        names.add(name)
    assert any(n.startswith("role-") for n in names) and len(names) > 20
