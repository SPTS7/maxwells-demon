import pytest
from pydantic import ValidationError

from maxwells_demon import resources
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.model.mcp import McpConfig, McpServer, load_mcp, save_mcp
from maxwells_demon.project import Project
from maxwells_demon.resources import ContentError, load_agents, load_skills


def _agent(name: str, desc: str = "Does things.", tier: str = "standard") -> str:
    return (f"---\nname: {name}\ndescription: {desc}\ntier: {tier}\n"
            "capabilities: [read, edit]\nmay_edit: ['studies/**']\n"
            "inputs: a study id\noutput: a report file\n---\nBody of " + name + ".\n")


def _skill(name: str, desc: str = "Use when testing.") -> str:
    return f"---\nname: {name}\ndescription: {desc}\nneeds:\n  arxiv: null\n---\nSkill {name}.\n"


@pytest.fixture
def shipped(tmp_path, monkeypatch):
    d = tmp_path / "shipped"
    (d / "agents").mkdir(parents=True)
    (d / "skills").mkdir(parents=True)
    monkeypatch.setattr(resources, "data_dir", lambda: d)
    return d


def test_project_agent_overrides_shipped(shipped, project):
    (shipped / "agents" / "reviewer.md").write_text(_agent("reviewer", "Shipped."), encoding="utf-8")
    (shipped / "agents" / "clerk.md").write_text(_agent("clerk", tier="fast"), encoding="utf-8")
    od = project.root / ".demon" / "agents"
    od.mkdir(parents=True, exist_ok=True)
    (od / "reviewer.md").write_text(_agent("reviewer", "Project."), encoding="utf-8")
    (od / "theorist.md").write_text(_agent("theorist"), encoding="utf-8")

    assert load_agents()["reviewer"].description == "Shipped."
    agents = load_agents(project)
    assert list(agents) == ["clerk", "reviewer", "theorist"]
    assert agents["reviewer"].description == "Project."
    assert agents["reviewer"].body.strip() == "Body of reviewer."
    assert agents["clerk"].tier == "fast"
    assert agents["theorist"].capabilities == ["read", "edit"]


def test_name_mismatch_is_content_error(shipped):
    p = shipped / "agents" / "reviewer.md"
    p.write_text(_agent("writer"), encoding="utf-8")
    with pytest.raises(ContentError) as e:
        load_agents()
    assert str(e.value).startswith(str(p))
    sd = shipped / "skills" / "plot"
    sd.mkdir()
    (sd / "SKILL.md").write_text(_skill("other"), encoding="utf-8")
    p.unlink()
    with pytest.raises(ContentError):
        load_skills()


def test_invalid_agent_is_content_error(shipped):
    p = shipped / "agents" / "x.md"
    p.write_text(_agent("x", tier="huge"), encoding="utf-8")
    with pytest.raises(ContentError) as e:
        load_agents()
    assert str(e.value).startswith(str(p))


def test_skill_folder_files_loaded(shipped, project):
    sd = shipped / "skills" / "fit-data"
    (sd / "scripts").mkdir(parents=True)
    skill_md = _skill("fit-data")
    (sd / "SKILL.md").write_text(skill_md, encoding="utf-8")
    (sd / "scripts" / "x.py").write_text("print(1)\n", encoding="utf-8")
    skills = load_skills(project)
    s = skills["fit-data"]
    assert s.files["SKILL.md"] == skill_md
    assert s.files["scripts/x.py"] == "print(1)\n"
    assert s.needs == {"arxiv": None}
    assert s.body.strip() == "Skill fit-data."
    # project override replaces the whole folder
    od = project.root / ".demon" / "skills" / "fit-data"
    od.mkdir(parents=True, exist_ok=True)
    (od / "SKILL.md").write_text(_skill("fit-data", "Use when overriding."), encoding="utf-8")
    s = load_skills(project)["fit-data"]
    assert s.description == "Use when overriding."
    assert "scripts/x.py" not in s.files


def test_skill_non_utf8_file_is_content_error(shipped):
    sd = shipped / "skills" / "bin"
    sd.mkdir()
    (sd / "SKILL.md").write_text(_skill("bin"), encoding="utf-8")
    bad = sd / "blob.dat"
    bad.write_bytes(b"\xff\xfe\x00\x80")
    with pytest.raises(ContentError) as e:
        load_skills()
    assert str(e.value).startswith(str(bad))


def test_skill_description_must_start_with_use_when(shipped):
    sd = shipped / "skills" / "bad"
    sd.mkdir()
    (sd / "SKILL.md").write_text(_skill("bad", "Fits data."), encoding="utf-8")
    with pytest.raises(ContentError):
        load_skills()


def test_mcp_server_needs_exactly_one_of_command_url():
    with pytest.raises(ValidationError):
        McpServer(name="a", capabilities={"arxiv": []})
    with pytest.raises(ValidationError):
        McpServer(name="a", command=["x"], url="http://x", capabilities={"arxiv": []})
    with pytest.raises(ValidationError):
        McpServer(name="a", command=["x"], capabilities={})
    with pytest.raises(ValidationError):
        McpServer(name="A", command=["x"], capabilities={"arxiv": []})
    McpServer(name="a", url="http://x", capabilities={"arxiv": []})


def test_env_value_rejected():
    with pytest.raises(ValidationError):
        McpServer(name="a", command=["x"], env=["KEY=abc"], capabilities={"c": []})
    McpServer(name="a", command=["x"], env=["KEY_1"], capabilities={"c": []})


def test_mcp_providers_and_roundtrip(project):
    assert load_mcp(project).servers == []
    cfg = McpConfig(servers=[
        McpServer(name="arxiv", command=["uvx", "arxiv-mcp"], capabilities={"arxiv": []}),
        McpServer(name="lit", url="https://x", env=["TOKEN"],
                  capabilities={"arxiv": ["search"], "inspire": ["q"]}),
    ])
    assert [(s.name, t) for s, t in cfg.providers("arxiv")] == [("arxiv", []), ("lit", ["search"])]
    assert cfg.providers("nope") == []
    save_mcp(project, cfg)
    assert load_mcp(project) == cfg


def test_old_config_gets_default_harnesses(project):
    cfg_path = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg_path)
    data.pop("harnesses", None)
    write_yaml(cfg_path, data)
    assert Project.find(project.root).config.harnesses == ["claude-code"]
    with pytest.raises(ValidationError):
        DemonConfig(toolkit_version="0.1.0", harnesses=["cursor"])


def test_generated_dirs_not_scanned_for_number_tags(project):
    for d in (".claude/skills/x", ".agents/skills/x", ".github/x"):
        p = project.root / d / "SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text("Quote it as 0.5 [C-9999].\n", encoding="utf-8")
    f = [x for x in run_checks(project, fast=True) if x.rule in ("numbers", "unchecked-tag")]
    assert f == []
