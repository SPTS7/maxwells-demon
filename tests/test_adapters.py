import json

import pytest
from hypothesis import assume, given, strategies as st

from maxwells_demon.adapters import ADAPTERS, claude, load_adapters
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
    assert r.notes == ["arxiv: npx -y arx; env KEY; capabilities literature-search"]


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
