import pytest
import os
import tempfile
from backend.investigation.tracers.repo_tools import RepoTools
from backend.investigation.tracers.base import BaseTracer

@pytest.fixture
def temp_repo():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "src", "styles"), exist_ok=True)
        os.makedirs(os.path.join(d, "src", "components"), exist_ok=True)
        with open(os.path.join(d, "src", "styles", "signup.module.css"), "w") as f:
            f.write(".signup-btn {\n  font-size: 12px;\n  color: #333;\n}\n")
        with open(os.path.join(d, "src", "components", "SignupForm.tsx"), "w") as f:
            f.write('export function SignupForm() {\n  return <button className="signup-btn text-sm">Sign Up</button>\n}\n')
        yield d

def test_grep_repo(temp_repo):
    tools = RepoTools(temp_repo)
    results = tools.grep("font-size", glob="**/*.css")
    assert len(results) >= 1
    assert "signup.module.css" in results[0]["file"]
    assert results[0]["line_number"] == 2

def test_read_file(temp_repo):
    tools = RepoTools(temp_repo)
    content = tools.read_file("src/styles/signup.module.css")
    assert "font-size: 12px" in content

def test_read_file_with_range(temp_repo):
    tools = RepoTools(temp_repo)
    content = tools.read_file("src/styles/signup.module.css", start_line=2, end_line=2)
    assert "font-size" in content

def test_list_directory(temp_repo):
    tools = RepoTools(temp_repo)
    entries = tools.list_directory("src")
    names = [e["name"] for e in entries]
    assert "styles" in names
    assert "components" in names

def test_get_file_tree(temp_repo):
    tools = RepoTools(temp_repo)
    tree = tools.get_file_tree(max_depth=3)
    assert "signup.module.css" in tree
