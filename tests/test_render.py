# SPDX-FileCopyrightText: 2026 Caleb Cushing
#
# SPDX-License-Identifier: MIT

"""Structure and compliance assertions over rendered variants."""

import json
import os
import re
import stat
import subprocess
import tomllib
import xml.etree.ElementTree as ET

import pytest
from conftest import ANSWERS, JAVA_ANSWERS, TEMPLATE, copy_template

SHARED_FILES = [
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".prettierignore",
    ".prettierrc.yaml",
    "package.json",
    "pyproject.toml",
    "REUSE.toml",
    ".envrc",
    ".tool-versions",
    ".lintstagedrc.cjs",
    "git-conventional-commits.yaml",
    "pnpm-workspace.yaml",
    "README.md",
    "AGENTS.md",
    ".config/agent/project.yaml",
    "CONTRIBUTING.md",
    ".config/git/hooks/heal.sh",
    ".config/git/hooks/pre-commit",
    ".config/git/hooks/pre-push",
    ".config/git/hooks/commit-msg",
    ".config/git/hooks/post-checkout",
    ".config/git/hooks/post-merge",
    "staged/.github/workflows/pre-commit.yml",
    "staged/.github/workflows/devtools-regression.yml",
]

AUTHORING_ONLY_SPECS = {
    "2026-09-07-template-repo-design.md",
    "2026-11-04-pnpm-migration-design.md",
    "2026-11-14-ruff-design.md",
    "2026-12-14-downstream-specs-design.md",
    "2026-12-18-render-lint-design.md",
}


@pytest.fixture(scope="session", params=["java", "typescript", "config"])
def generated(request, tmp_path_factory):
    dst = tmp_path_factory.mktemp(f"render-{request.param}")
    return copy_template(dst, ANSWERS[request.param]), ANSWERS[request.param]


def test_copier_answers(generated):
    dst, answers = generated
    text = (dst / ".copier-answers.yml").read_text()
    assert "_src_path:" in text
    assert "_commit:" in text
    assert "project_purpose:" in text
    assert "project_usage:" in text
    assert "docs_license:" in text
    if answers["template_type"] == "config":
        assert "project_kind:" not in text
    else:
        assert "project_kind:" in text
    # the answers file carries its header from the template, so copier
    # updates never strip the consumer's coverage; the tag is split so
    # reuse cannot read this source as an SPDX expression
    assert "SPDX-License" + "-Identifier: MIT" in text


def test_no_jinja_leak(generated):
    dst, _ = generated
    assert not [p for p in dst.rglob("*") if p.suffix == ".jinja"]


def test_no_copier_config_leak(generated):
    dst, _ = generated
    assert not (dst / "copier.yml").exists()
    assert not (dst / "copier.yaml").exists()


def test_no_opencode_artifacts(generated):
    dst, _ = generated
    assert not [p for p in dst.rglob("*") if "opencode" in p.name.lower()]


def test_superpowers_plans_are_not_tracked():
    tracked = subprocess.run(
        ["git", "ls-files", "docs/superpowers/plans"],
        cwd=TEMPLATE,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert tracked == []


def test_superpowers_plans_are_ignored(generated):
    dst, _ = generated
    for path in (TEMPLATE / ".gitignore", dst / ".gitignore"):
        assert "docs/superpowers/plans/" in path.read_text().splitlines()


def test_shared_files_present(generated):
    dst, _ = generated
    for rel in SHARED_FILES:
        assert (dst / rel).exists(), f"missing shared file: {rel}"


def test_render_is_prettier_clean(generated):
    """Raw render bytes pass the render's own prettier rules; consumers'
    CI checks exactly these bytes, before any hook heals them."""
    dst, _ = generated
    result = subprocess.run(
        ["pnpm", "exec", "prettier", "--ignore-unknown", "--check", str(dst)],
        cwd=TEMPLATE,
        check=False,
    )
    assert result.returncode == 0, "raw render fails prettier; the [warn] lines above name the files"


def test_shared_specs_render(generated):
    dst, _ = generated
    rendered = {path.name for path in (dst / "docs/superpowers/specs").glob("*.md")}
    authoring = {path.name for path in (TEMPLATE / "docs/superpowers/specs").glob("*.md")}
    assert rendered == authoring - AUTHORING_ONLY_SPECS


def test_shared_specs_keep_literal_jinja_examples(generated):
    dst, _ = generated
    specs = dst / "docs/superpowers/specs"
    config = (specs / "2026-11-23-agent-project-config-design.md").read_text()
    contract = (specs / "2026-11-05-update-contract-design.md").read_text()
    headerless = (specs / "2026-11-05-headerless-licensing-design.md").read_text()
    lineage = (specs / "2026-11-07-copyright-lineage-design.md").read_text()
    assert "repo: {{ project_name }}" in config
    assert "{% if template_type == 'java' %}.mvn{% endif %}" in contract
    assert "{{ license }}" in headerless
    assert "{{ copyright_holder }}" in lineage


def test_shared_specs_use_docs_license_answer(tmp_path):
    answers = {**ANSWERS["config"], "docs_license": "MIT"}
    specs = copy_template(tmp_path, answers) / "docs/superpowers/specs"
    paths = list(specs.glob("*.md"))
    assert paths
    license_tag = "SPDX-License" + "-Identifier: MIT"
    for path in paths:
        header = path.read_text().split("-->", 1)[0]
        assert license_tag in header, path.name


def test_agent_project_config_matches_authoring(generated):
    """The generated config differs from the authoring copy only in repo."""
    dst, answers = generated
    rendered = (dst / ".config/agent/project.yaml").read_text()
    authoring = (TEMPLATE / ".config/agent/project.yaml").read_text()
    expected = authoring.replace("repo: base-template", f"repo: {answers['project_name']}", 1)
    assert rendered == expected
    assert "{{" not in rendered
    assert "{%" not in rendered


def test_agent_project_config_template_uses_project_name():
    source = (TEMPLATE / ".config/agent/project.yaml.jinja").read_text()
    assert "repo: {{ project_name }}" in source


def test_agent_project_config_carries_header(generated):
    dst, _ = generated
    text = (dst / ".config/agent/project.yaml").read_text()
    copyright_line = "# SPDX-FileCopyright" + "Text: 2026 Caleb Cushing"
    license_line = "# SPDX-License" + "-Identifier: CC0-1.0"
    assert text.startswith(copyright_line + "\n")
    assert license_line in text
    assert (
        "# yaml-language-server: $schema=https://raw.githubusercontent.com/"
        "xenoterracide/agent-skills/develop/schemas/project.schema.json"
    ) in text


def test_agent_project_config_uses_shared_xtc_tracker():
    text = (TEMPLATE / ".config/agent/project.yaml").read_text()
    for line in (
        "  kind: jira",
        "  skill: jira-workflow",
        "  site: xenoterracide.atlassian.net",
        "  project: XTC",
        "  retrospective_epic: XTC-86",
        "  board: 3",
        '    project_prefix: "project:"',
        "    captured: Added to backlog",
        "    dropped: Canceled",
        "    reviewing_to_done: 41",
        "    dropped_to_captured: 8",
    ):
        assert line in text


def test_agents_points_at_project_config(generated):
    dst, _ = generated
    text = (dst / "AGENTS.md").read_text()
    assert ".config/agent/project.yaml" in text
    assert "tracker facts" in text


def test_agents_points_at_shared_specs(generated):
    dst, _ = generated
    text = (dst / "AGENTS.md").read_text()
    assert "docs/superpowers/specs/" in text
    assert "2026-11-05-update-contract-design.md" in text


def test_authoring_agents_requires_spec_twins():
    text = (TEMPLATE / "AGENTS.md").read_text()
    assert "`.md.jinja` twin" in text


def test_authoring_agents_points_at_project_config():
    text = (TEMPLATE / "AGENTS.md").read_text()
    assert ".config/agent/project.yaml" in text
    assert "tracker facts" in text


def test_readme_serves_project_readers(generated):
    dst, answers = generated
    readme = (dst / "README.md").read_text()
    assert "# Sample" in readme
    assert answers["project_purpose"] in readme
    assert answers["project_usage"] in readme
    assert "## Install" in readme
    assert "## Use" in readme
    assert readme.index("## Use") < readme.index("## Install")
    assert "[CONTRIBUTING.md](CONTRIBUTING.md)" in readme
    assert "[AGENTS.md](AGENTS.md)" in readme
    assert answers["license"] in readme or "PolyForm-Small-Business-1.0.0" in readme
    license_urls = {
        "GPL-3.0-or-later": "https://www.gnu.org/licenses/gpl-3.0.txt",
        "Apache-2.0": "https://www.apache.org/licenses/LICENSE-2.0.txt",
        "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/legalcode",
        "MIT": "https://opensource.org/licenses/MIT",
    }
    if answers["license"] == "PolyForm-Small-Business-1.0.0 OR PolyForm-Noncommercial-1.0.0":
        assert "[PolyForm-Small-Business-1.0.0](https://polyformproject.org/licenses/small-business/1.0.0/)" in readme
        assert "[PolyForm-Noncommercial-1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/)" in readme
    else:
        assert f"]({license_urls[answers['license']]})" in readme
    assert answers["docs_license"] in readme
    assert "](https://creativecommons.org/licenses/by-nc-sa/4.0/)" in readme
    assert "Each file carries its own SPDX header." in readme
    assert re.search(r"Copyright © 2015-\d{4} Caleb Cushing", readme)
    assert "[LICENSES](LICENSES)" in readme
    for text in (
        "npm run contribute",
        "direnv allow",
        "staged/.github/workflows",
        "./mvnw -q verify",
        "uvx copier update",
        "Renovate",
        "src/testIntegration/java",
        "test-fixtures",
    ):
        assert text not in readme, f"contributor detail in README: {text}"
    other_kind = ("java -jar", "npm install --global", "pnpm add --global")
    for text in other_kind:
        assert text not in readme, f"other artifact kind in README: {text}"
    if answers["template_type"] == "java":
        assert "<groupId>com.example</groupId>" in readme
        assert "<artifactId>sample</artifactId>" in readme
        assert "<version>0.0.0</version>" in readme
        assert 'implementation("com.example:sample:0.0.0")' in readme
    elif answers["template_type"] == "typescript":
        assert "pnpm add @example/sample" in readme
    else:
        assert "Copy the configuration files you need into your project." in readme


def test_readme_uses_docs_license_answer(tmp_path):
    answers = {**ANSWERS["config"], "docs_license": "MIT"}
    readme = (copy_template(tmp_path, answers) / "README.md").read_text()
    assert "SPDX-License" + "-Identifier: MIT" in readme
    assert "Documentation: [MIT](https://opensource.org/licenses/MIT)" in readme
    assert "CC-BY-NC-SA-4.0" not in readme


@pytest.mark.parametrize(
    "license",
    ["GPL-3.0-or-later", "Apache-2.0", "MIT", "CC0-1.0"],
)
def test_non_default_license_renders_prettier_clean(tmp_path, license):
    """The README's non-PolyForm branch renders prettier-clean too."""
    answers = {**ANSWERS["config"], "license": license}
    dst = copy_template(tmp_path, answers)
    result = subprocess.run(
        ["pnpm", "exec", "prettier", "--ignore-unknown", "--check", str(dst)],
        cwd=TEMPLATE,
        check=False,
    )
    assert result.returncode == 0, f"{license} render fails prettier"


@pytest.mark.parametrize("variant", ["java", "typescript", "config"])
def test_readme_answers_have_defaults(tmp_path, variant):
    omitted = ("project_purpose", "project_usage", "project_kind", "docs_license", "docs_license_url")
    answers = {key: value for key, value in ANSWERS[variant].items() if key not in omitted}
    readme = (copy_template(tmp_path / variant, answers) / "README.md").read_text()
    expected = {
        "java": (
            "Sample is a Java project.",
            "Add the library to your build, then call its public API.",
            'implementation("com.example:sample:0.0.0")',
        ),
        "typescript": (
            "Sample is a TypeScript project.",
            "Import the package, then call its exported API.",
            "pnpm add @example/sample",
        ),
        "config": (
            "Sample is a config project.",
            "Copy the configuration files into your project and adjust the values.",
            "Copy the configuration files you need into your project.",
        ),
    }[variant]
    for text in expected:
        assert text in readme


@pytest.mark.parametrize("variant", ["java", "typescript"])
def test_readme_installs_cli_without_library_coordinates(tmp_path, variant):
    readme = (copy_template(tmp_path / variant, {**ANSWERS[variant], "project_kind": "cli"}) / "README.md").read_text()
    if variant == "java":
        assert "`Main-Class` in the jar manifest" in readme
        assert "java -jar <jar-file>" in readme
        assert "<dependency>" not in readme
        assert "implementation(" not in readme
    else:
        assert "Add a `bin` field to `package.json` before publishing." in readme
        assert "npm install --global @example/sample" in readme
        assert "pnpm add --global @example/sample" in readme
        assert "pnpm add @example/sample" not in readme


def test_contributing_carries_contributor_work(generated):
    dst, _ = generated
    text = (dst / "CONTRIBUTING.md").read_text()
    assert "npm run contribute" in text
    assert "direnv allow" in text
    assert "pnpm verify" in text
    assert "uvx copier update --trust" in text
    assert "Renovate opens an update PR" in text
    assert "staged/.github/workflows" not in text


def test_old_hooks_absent(generated):
    dst, _ = generated
    assert not (dst / "git").exists()
    for name in ("sync-tooling", "check-yarn-env"):
        assert not (dst / ".config/git/hooks" / name).exists()


def test_prettierrc_config_is_yaml_cc0(generated):
    """The yaml config replaces the cjs and yml names; it carries CC0."""
    dst, _ = generated
    assert not (dst / ".prettierrc.cjs").exists()
    assert not (dst / ".prettierrc.yml").exists()
    license_line = "# SPDX-License" + "-Identifier: CC0-1.0"
    assert license_line in (dst / ".prettierrc.yaml").read_text()


def test_copier_config_is_yaml_cc0():
    """Copier accepts copier.yaml; the authoring copy carries CC0."""
    license_line = "# SPDX-License" + "-Identifier: CC0-1.0"
    assert license_line in (TEMPLATE / "copier.yaml").read_text()


def test_prettierrc_plugins_are_dev_dependencies(generated):
    """Lint passes --ignore-unknown, so a plugin missing from devDependencies
    would silently skip its file type; every named plugin must ship."""
    dst, _ = generated
    plugins = re.findall(r'^\s+- "?([\w@/.-]+)"?$', (dst / ".prettierrc.yaml").read_text(), re.MULTILINE)
    dev_deps = json.loads((dst / "package.json").read_text())["devDependencies"]
    assert plugins, "no plugin list in .prettierrc.yaml"
    for plugin in plugins:
        assert plugin in dev_deps, f"prettier plugin not installed: {plugin}"


def test_envrc_is_heal_form(generated):
    """Dirty worktrees drop gitignored template files; the render must win."""
    dst, _ = generated
    content = (dst / ".envrc").read_text()
    assert "./.config/git/hooks/heal.sh" in content
    assert ".share" not in content


def test_rendered_supersedes_static(generated):
    dst, _ = generated
    for rel in (".tool-versions", "REUSE.toml", ".lintstagedrc.cjs"):
        content = (dst / rel).read_text()
        assert "{{" not in content
        assert ".share" not in content


def test_tool_versions_matches_authoring(generated):
    """Renders carry the authoring common pins plus the variant's lines."""
    dst, answers = generated
    common = (TEMPLATE / ".tool-versions").read_text()
    rendered = (dst / ".tool-versions").read_text()
    if answers["template_type"] == "java":
        assert rendered == "java temurin-25.0.5+8.0.LTS\nktlint 1.8.0\n" + common
    else:
        assert rendered == common


def test_heal_is_executable(generated):
    dst, _ = generated
    st = (dst / ".config/git/hooks/heal.sh").stat()
    assert st.st_mode & stat.S_IXUSR


def test_no_git_dir_in_render(generated):
    """Copier replaces its default excludes when _exclude is set; .git must stay."""
    dst, _ = generated
    assert not (dst / ".git").exists(), "template clone's .git leaked into render"


def test_no_lockfiles_in_output(generated):
    dst, _ = generated
    assert not (dst / "pnpm-lock.yaml").exists()
    assert not (dst / "uv.lock").exists()


def test_package_json_is_valid_json(generated):
    dst, _ = generated
    data = json.loads((dst / "package.json").read_text())
    # the exact version is Renovate's to bump (customManagers matches the
    # seed in package.json.jinja); the render must only carry a valid pin
    assert re.fullmatch(r"pnpm@\d+\.\d+\.\d+", data["packageManager"])


def _strip_jinja(text: str) -> str:
    text = re.sub(r"\{%[^%]*%\}", "", text)
    return re.sub(r"\{\{[^{}]*\}\}", "x", text)


def test_package_json_defines_the_shared_tool_set():
    """The authoring package.json names the shared tools; ranges are floors."""
    authoring = json.loads((TEMPLATE / "package.json").read_text())
    rendered = json.loads(_strip_jinja((TEMPLATE / "package.json.jinja").read_text()))
    # authoring-only tools never reach a render: renovate validates this
    # repo's template authoring, a job consumers never do
    authoring_only = {"renovate"}
    assert set(authoring["devDependencies"]) - authoring_only <= set(rendered["devDependencies"])


def test_tracked_files_end_with_a_newline():
    """insert_final_newline holds where prettier cannot check."""
    vendored = {
        # upstream maven wrapper sources, kept byte-faithful; their renders
        # end with a newline through the raw block instead
        "{% if template_type == 'java' %}mvnw{% endif %}.jinja",
        "{% if template_type == 'java' %}mvnw.cmd{% endif %}.jinja",
    }
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=TEMPLATE, capture_output=True, check=True).stdout.split(
        b"\0"
    )
    for raw in tracked:
        if not raw:
            continue
        rel = raw.decode()
        if rel in vendored:
            continue
        assert (TEMPLATE / rel).read_bytes().endswith(b"\n"), f"no final newline: {rel}"


def test_pyproject_toml_is_valid(generated):
    dst, _ = generated
    data = tomllib.loads((dst / "pyproject.toml").read_text())
    assert data["project"]["name"] == "sample"


def test_render_dev_group_is_only_reuse(generated):
    """Renders run reuse and nothing else python: the pre-commit annotate
    rows and the license job. Renovate's hosted app runs copier on its
    own infrastructure - the git history of every consumer shows it -
    so the manual refresh documents uvx copier, and a dev group beyond
    reuse pushes every consumer into a lock migration copier cannot
    deliver."""
    dst, _ = generated
    dev = tomllib.loads((dst / "pyproject.toml").read_text())["dependency-groups"]["dev"]
    assert dev == ["reuse>=6.2.0"]


def test_ruff_is_provisioned_and_configured(generated):
    """The authoring python lints on every push; renders never require
    ruff - their locks are consumer-owned and copier cannot deliver a
    dependency into them. line-length 120 matches prettier, and include
    scopes ruff to python - 0.17 also formats markdown and lints
    pyproject.toml, both prettier's files."""
    dst, _ = generated
    data = tomllib.loads((TEMPLATE / "pyproject.toml").read_text())
    dev = data["dependency-groups"]["dev"]
    assert any(dep.startswith("ruff") for dep in dev)
    assert data["tool"]["ruff"]["line-length"] == 120
    assert data["tool"]["ruff"]["include"] == ["*.py", "**/*.py"]
    assert ".ruff_cache" in (TEMPLATE / ".gitignore").read_text()
    rendered = tomllib.loads((dst / "pyproject.toml").read_text())
    render_dev = rendered["dependency-groups"]["dev"]
    assert not any(dep.startswith("ruff") for dep in render_dev)
    assert "ruff" not in rendered.get("tool", {})


def test_java_layout(generated):
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    for rel in [
        "pom.xml",
        "mvnw",
        "mvnw.cmd",
        ".mvn/jvm.config",
        ".config/checkstyle/main.xml",
        ".config/checkstyle/test.xml",
        ".config/checkstyle/testFixtures.xml",
        ".config/checkstyle/testIntegration.xml",
        ".config/spotbugs/exclude.xml",
        "module/sample/pom.xml",
        "module/sample/src/main/java/module-info.java",
        "module/sample/src/main/java/com/example/sample/Example.java",
        "module/sample/src/test/java/com/example/sample/blackbox/ExampleTest.java",
        "module/sample-test-fixtures/pom.xml",
        "module/sample-test-fixtures/src/main/java/module-info.java",
        "module/sample-test-fixtures/src/main/java/com/example/sample/fixtures/SampleFixture.java",
        "module/sample-test-fixtures/src/main/java/com/example/sample/fixtures/package-info.java",
        "module/sample-test/pom.xml",
        "module/sample-test/src/test/java/module-info.java",
        "module/sample-test/src/test/java/com/example/sample/test/ConsumerTest.java",
        "module/sample-test/src/test-whitebox/java/com/example/sample/WhiteboxTest.java",
        "staged/.github/workflows/test.yml",
    ]:
        assert (dst / rel).exists(), f"missing java file: {rel}"
    assert not (dst / "packages").exists()
    # every render carries the pnpm hardening; java is not a workspace
    assert "packages:" not in (dst / "pnpm-workspace.yaml").read_text()


def test_java_extra_source_roots_are_wired(generated):
    """Every extra source root gets a config and a compile-time wiring."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()

    def plugins(path):
        qualified = "/".join(f"{ns}{part}" for part in path.split("/"))
        node = root.find(qualified)
        return {p.findtext(f"{ns}artifactId"): p for p in node.findall(f"{ns}plugin")}

    def executions(plugin):
        return {e.findtext(f"{ns}id"): e for e in plugin.findall(f"{ns}executions/{ns}execution")}

    build = plugins("build/plugins")
    assert "build-helper-maven-plugin" not in build

    checkstyles = executions(build["maven-checkstyle-plugin"])
    expected_checkstyles = {
        "checkstyle-main": ("main.xml", "src/main/java"),
        "checkstyle-test": ("test.xml", "src/test/java"),
        "checkstyle-test-whitebox": ("test.xml", "src/test-whitebox/java"),
        "checkstyle-testFixtures": ("testFixtures.xml", "src/testFixtures/java"),
        "checkstyle-testIntegration": ("testIntegration.xml", "src/testIntegration/java"),
    }
    assert set(checkstyles) == set(expected_checkstyles)
    for name, (config, source) in expected_checkstyles.items():
        execution = checkstyles[name]
        assert execution.findtext(f"{ns}phase") == "verify"
        assert execution.findtext(f"{ns}goals/{ns}goal") == "check"
        location = execution.findtext(f"{ns}configuration/{ns}configLocation")
        assert location.strip().endswith(f"/.config/checkstyle/{config}")
        directory = execution.findtext(f"{ns}configuration/{ns}sourceDirectories/{ns}sourceDirectory")
        assert directory == "${project.basedir}/" + source


def test_java_failsafe_runs_integration_tests(generated):
    """Integration tests share the *Test name and get their own output."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()

    def plugins(path):
        qualified = "/".join(f"{ns}{part}" for part in path.split("/"))
        node = root.find(qualified)
        return {p.findtext(f"{ns}artifactId"): p for p in node.findall(f"{ns}plugin")}

    def executions(plugin):
        return {e.findtext(f"{ns}id"): e for e in plugin.findall(f"{ns}executions/{ns}execution")}

    managed = plugins("build/pluginManagement/plugins")["maven-failsafe-plugin"].find(f"{ns}configuration")
    assert managed.findtext(f"{ns}useModulePath") == "true"
    assert managed.findtext(f"{ns}testClassesDirectory") == "${project.build.directory}/integration-test-classes"
    assert [i.text for i in managed.findall(f"{ns}includes/{ns}include")] == ["**/*Test.java", "**/*IT.java"]
    classpath = [c.text for c in managed.findall(f"{ns}additionalClasspathElements/{ns}additionalClasspathElement")]
    assert classpath == []

    failsafe = executions(plugins("build/plugins")["maven-failsafe-plugin"])
    assert set(failsafe) == {"test-integration"}
    assert [g.text for g in failsafe["test-integration"].findall(f"{ns}goals/{ns}goal")] == [
        "integration-test",
        "verify",
    ]

    compiler = executions(plugins("build/plugins")["maven-compiler-plugin"])
    it = compiler["test-integration-compile"]
    assert it.findtext(f"{ns}phase") == "test-compile"
    assert it.findtext(f"{ns}goals/{ns}goal") == "testCompile"
    assert it.findtext(f"{ns}configuration/{ns}outputDirectory") == (
        "${project.build.directory}/integration-test-classes"
    )
    assert it.findtext(f"{ns}configuration/{ns}generatedTestSourcesDirectory").strip() == (
        "${project.build.directory}/generated-test-sources/test-integration-annotations"
    )
    roots = it.findall(f"{ns}configuration/{ns}compileSourceRoots/{ns}compileSourceRoot")
    assert [r.text for r in roots] == ["${project.basedir}/src/testIntegration/java"]
    assert it.findtext(f"{ns}configuration/{ns}useModulePath") is None


def test_java_nullaway_checks_tests(generated):
    """NullAway checks main and test compilations with JSpecify flags."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    compiler = root.find(
        f"{ns}build/{ns}pluginManagement/{ns}plugins/{ns}plugin[{ns}artifactId='maven-compiler-plugin']"
    )
    base_args = [a.text for a in compiler.findall(f"{ns}configuration/{ns}compilerArgs/{ns}arg")]
    base = next(a for a in base_args if "-Xplugin:ErrorProne" in a)
    for flag in (
        "-Xep:NullAway:ERROR",
        "-XepOpt:NullAway:JSpecifyMode=true",
        "-XepOpt:NullAway:OnlyNullMarked=true",
        "-XepOpt:NullAway:CheckOptionalEmptiness=true",
        "-XepOpt:NullAway:AcknowledgeRestrictiveAnnotations=true",
        "-XepOpt:NullAway:JSpecifyJDKModels=true",
        "-XepOpt:NullAway:HandleWildcardGenerics=true",
        "-XepOpt:NullAway:HandleTestAssertionLibraries=true",
    ):
        assert flag in base, flag
    assert "NullAway:OFF" not in base
    assert "-XepOpt:NullAway:JSpecifyExperimental=true" not in base
    assert "-XepOpt:NullAway:WarnOnGenericInferenceFailure=true" not in base

    main_args = []
    for execution in compiler.findall(f"{ns}executions/{ns}execution"):
        exec_id = execution.findtext(f"{ns}id")
        if exec_id == "default-compile":
            main_args = [a.text for a in execution.findall(f"{ns}configuration/{ns}compilerArgs/{ns}arg")]
        if exec_id in {"default-testCompile", "test-whitebox-compile", "test-integration-compile"}:
            assert execution.find(f"{ns}configuration/{ns}compilerArgs") is None, exec_id
    main = next(a for a in main_args if "-Xplugin:ErrorProne" in a)
    for flag in (
        "-Xep:NullAway:ERROR",
        "-XepOpt:NullAway:JSpecifyMode=true",
        "-XepOpt:NullAway:JSpecifyJDKModels=true",
        "-XepOpt:NullAway:HandleWildcardGenerics=true",
    ):
        assert flag in main, flag
    assert "-XepOpt:NullAway:JSpecifyExperimental=true" not in main
    assert "-XepOpt:NullAway:WarnOnGenericInferenceFailure=true" not in main

    for rel in (
        "module/sample/src/test/java/module-info.java",
        "module/sample-test/src/test/java/module-info.java",
    ):
        text = (dst / rel).read_text()
        assert "@NullMarked module" in text
        assert "requires static org.jspecify;" in text
    test_pom = ET.parse(dst / "module/sample-test/pom.xml").getroot()
    deps = {d.findtext(f"{ns}artifactId"): d for d in test_pom.findall(f"{ns}dependencies/{ns}dependency")}
    assert deps["jspecify"].findtext(f"{ns}scope") == "provided"


def test_java_publishes_fixtures_module(generated):
    """Fixtures publish as their own module, not a classifier jar."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    modules = [m.text for m in root.findall(f"{ns}modules/{ns}module")]
    assert modules == ["module/sample", "module/sample-test-fixtures", "module/sample-test"]

    fixtures = ET.parse(dst / "module/sample-test-fixtures/pom.xml").getroot()
    assert fixtures.findtext(f"{ns}artifactId") == "sample-test-fixtures"
    deps = {d.findtext(f"{ns}artifactId"): d for d in fixtures.findall(f"{ns}dependencies/{ns}dependency")}
    assert deps["sample"].findtext(f"{ns}scope") is None
    info = (dst / "module/sample-test-fixtures/src/main/java/module-info.java").read_text()
    assert "module com.example.sample.fixtures" in info
    assert "requires transitive com.example.sample;" in info

    managed = {
        d.findtext(f"{ns}artifactId"): d
        for d in root.findall(f"{ns}dependencyManagement/{ns}dependencies/{ns}dependency")
    }
    assert managed["sample"].findtext(f"{ns}version") == "${project.version}"
    assert managed["sample-test-fixtures"].findtext(f"{ns}version") == "${project.version}"

    jar_plugin = next(
        p
        for p in root.findall(f"{ns}build/{ns}pluginManagement/{ns}plugins/{ns}plugin")
        if p.findtext(f"{ns}artifactId") == "maven-jar-plugin"
    )
    assert jar_plugin.findall(f"{ns}executions/{ns}execution") == []

    checkstyle = next(
        p
        for p in fixtures.findall(f"{ns}build/{ns}plugins/{ns}plugin")
        if p.findtext(f"{ns}artifactId") == "maven-checkstyle-plugin"
    )
    fixture_execs = {e.findtext(f"{ns}id"): e for e in checkstyle.findall(f"{ns}executions/{ns}execution")}
    assert fixture_execs["checkstyle-main"].findtext(f"{ns}configuration/{ns}skip") == "true"
    source = fixture_execs["checkstyle-testFixtures"].findtext(
        f"{ns}configuration/{ns}sourceDirectories/{ns}sourceDirectory"
    )
    assert source == "${project.basedir}/src/main/java"


def test_java_renders_a_consumer_test_module(generated):
    """Consumer tests live in a module that depends on main and fixtures."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "module/sample-test/pom.xml").getroot()
    assert root.findtext(f"{ns}artifactId") == "sample-test"
    assert root.findtext(f"{ns}properties/{ns}maven.deploy.skip") == "true"
    deps = {d.findtext(f"{ns}artifactId"): d for d in root.findall(f"{ns}dependencies/{ns}dependency")}
    assert deps["sample"].findtext(f"{ns}scope") == "test"
    assert deps["sample-test-fixtures"].findtext(f"{ns}scope") == "test"
    info = (dst / "module/sample-test/src/test/java/module-info.java").read_text()
    assert "module com.example.sample.test" in info
    assert "requires com.example.sample.fixtures;" in info


def test_java_whitebox_suite_runs_on_the_classpath(generated):
    """Whitebox tests compile to their own output and skip the module path."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()

    def plugins(path):
        qualified = "/".join(f"{ns}{part}" for part in path.split("/"))
        node = root.find(qualified)
        return {p.findtext(f"{ns}artifactId"): p for p in node.findall(f"{ns}plugin")}

    def executions(plugin):
        return {e.findtext(f"{ns}id"): e for e in plugin.findall(f"{ns}executions/{ns}execution")}

    compiler = executions(plugins("build/plugins")["maven-compiler-plugin"])["test-whitebox-compile"]
    assert compiler.findtext(f"{ns}phase") == "test-compile"
    assert compiler.findtext(f"{ns}goals/{ns}goal") == "testCompile"
    assert compiler.findtext(f"{ns}configuration/{ns}outputDirectory") == (
        "${project.build.directory}/test-whitebox-classes"
    )
    roots = compiler.findall(f"{ns}configuration/{ns}compileSourceRoots/{ns}compileSourceRoot")
    assert [r.text for r in roots] == ["${project.basedir}/src/test-whitebox/java"]

    surefire = executions(plugins("build/plugins")["maven-surefire-plugin"])["test-whitebox"]
    assert surefire.findtext(f"{ns}phase") == "test"
    assert surefire.findtext(f"{ns}configuration/{ns}useModulePath") == "false"
    assert surefire.findtext(f"{ns}configuration/{ns}testClassesDirectory") == (
        "${project.build.directory}/test-whitebox-classes"
    )
    includes = surefire.findall(f"{ns}configuration/{ns}includes/{ns}include")
    assert [i.text for i in includes] == ["**/*Test.java"]


def test_java_pins_the_source_plugin(generated):
    """Every render resolves the source jar goal through one pinned version."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    assert root.findtext(f"{ns}properties/{ns}maven-source-plugin.version") == "3.4.0"
    plugin = root.find(f"{ns}build/{ns}pluginManagement/{ns}plugins/{ns}plugin[{ns}artifactId='maven-source-plugin']")
    assert plugin is not None
    assert plugin.findtext(f"{ns}groupId") == "org.apache.maven.plugins"
    assert plugin.findtext(f"{ns}version") == "${maven-source-plugin.version}"


def test_java_pins_the_dependency_plugin(generated):
    """Every render resolves the analyze goal through one pinned version."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    assert root.findtext(f"{ns}properties/{ns}maven-dependency-plugin.version") == "3.11.0"
    plugin = root.find(
        f"{ns}build/{ns}pluginManagement/{ns}plugins/{ns}plugin[{ns}artifactId='maven-dependency-plugin']"
    )
    assert plugin is not None
    assert plugin.findtext(f"{ns}groupId") == "org.apache.maven.plugins"
    assert plugin.findtext(f"{ns}version") == "${maven-dependency-plugin.version}"


def test_java_analyzes_dependencies_at_verify(generated):
    """Analyze-only fails the build on unused and undeclared dependencies."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    plugin = root.find(f"{ns}build/{ns}plugins/{ns}plugin[{ns}artifactId='maven-dependency-plugin']")
    assert plugin is not None
    execution = plugin.find(f"{ns}executions/{ns}execution[{ns}id='analyze-dependencies']")
    assert execution is not None
    assert execution.findtext(f"{ns}phase") == "verify"
    assert [g.text for g in execution.findall(f"{ns}goals/{ns}goal")] == ["analyze-only"]
    assert execution.findtext(f"{ns}configuration/{ns}failOnWarning") == "true"
    ignores = [
        e.text.strip()
        for e in execution.findall(
            f"{ns}configuration/{ns}ignoredUnusedDeclaredDependencies/{ns}ignoredUnusedDeclaredDependency"
        )
    ]
    assert set(ignores) == {"org.junit.jupiter:junit-jupiter-params", "org.junit.jupiter:junit-jupiter-engine"}


def test_java_dependency_management_pins_runtime_annotations_to_provided(generated):
    """Runtime-only annotation and logging jars stay off the runtime classpath."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    dependencies = {
        d.findtext(f"{ns}artifactId"): d
        for d in root.findall(f"{ns}dependencyManagement/{ns}dependencies/{ns}dependency")
    }
    assert set(dependencies) == {
        "sample",
        "sample-test-fixtures",
        "jspecify",
        "error_prone_annotations",
        "jsr305",
        "checker-qual",
        "logback-classic",
        "junit-bom",
        "assertj-core",
    }
    for module in ("sample", "sample-test-fixtures"):
        assert dependencies[module].findtext(f"{ns}version") == "${project.version}"
    properties = {p.tag.removeprefix(ns) for p in root.findall(f"{ns}properties/*")}
    assert {"jsr305.version", "checker-qual.version", "logback-classic.version"} <= properties
    for name in ("jsr305", "error_prone_annotations", "checker-qual", "logback-classic"):
        entry = dependencies[name]
        assert entry.findtext(f"{ns}scope") == "provided"
        assert entry.find(f"{ns}version") is not None
    assert not any(name.startswith("spring-boot") for name in dependencies)


def test_java_enforcer_bans_dependencies_and_versions(generated):
    """Enforcer fails builds on banned artifacts and unstable versions."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()

    properties = {p.tag.removeprefix(ns) for p in root.findall(f"{ns}properties/*")}
    assert "maven-enforcer-plugin.version" in properties
    managed = root.find(
        f"{ns}build/{ns}pluginManagement/{ns}plugins/{ns}plugin[{ns}artifactId='maven-enforcer-plugin']"
    )
    assert managed is not None
    assert managed.findtext(f"{ns}version") == "${maven-enforcer-plugin.version}"

    plugins = root.find(f"{ns}build/{ns}plugins")
    assert plugins is not None
    enforcer = plugins.find(f"{ns}plugin[{ns}artifactId='maven-enforcer-plugin']")
    assert enforcer is not None

    execution = enforcer.find(f"{ns}executions/{ns}execution[{ns}id='enforce']")
    assert execution is not None
    assert execution.findtext(f"{ns}phase") == "validate"
    assert [g.text for g in execution.findall(f"{ns}goals/{ns}goal")] == ["enforce"]

    banned = execution.find(f"{ns}configuration/{ns}rules/{ns}bannedDependencies")
    assert banned is not None
    excludes = [e.text for e in banned.findall(f"{ns}excludes/{ns}exclude")]
    assert set(excludes) == {
        "org.slf4j:slf4j-nop",
        "junit:junit",
        "com.google.code.findbugs:jsr305:*:*:runtime",
        "com.google.errorprone:error_prone_annotations:*:*:runtime",
        "org.checkerframework:checker-qual:*:*:runtime",
        "ch.qos.logback:logback-classic:*:*:runtime",
    }
    assert banned.findtext(f"{ns}searchTransitive") == "true"

    assert banned.find(f"{ns}includes") is None

    release = execution.find(f"{ns}configuration/{ns}rules/{ns}requireReleaseDeps")
    assert release is not None
    assert release.findtext(f"{ns}failWhenParentIsSnapshot") == "false"
    assert release.findall(f"{ns}excludes/{ns}exclude") == []


def test_java_enforcer_requires_dependency_convergence(generated):
    """Nearest-wins resolution hides version conflicts; enforcer fails them."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    enforcer = root.find(f"{ns}build/{ns}plugins/{ns}plugin[{ns}artifactId='maven-enforcer-plugin']")
    assert enforcer is not None
    execution = enforcer.find(f"{ns}executions/{ns}execution[{ns}id='enforce']")
    assert execution is not None
    assert execution.find(f"{ns}configuration/{ns}rules/{ns}dependencyConvergence") is not None


def test_java_attaches_the_sources_jar(generated):
    """Every module attaches sources at package without a module POM edit."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()
    plugins = root.find(f"{ns}build/{ns}plugins")
    assert plugins is not None
    plugin = plugins.find(f"{ns}plugin[{ns}artifactId='maven-source-plugin']")
    assert plugin is not None
    assert plugin.findtext(f"{ns}groupId") == "org.apache.maven.plugins"
    executions = plugin.findall(f"{ns}executions/{ns}execution")
    assert [execution.findtext(f"{ns}id") for execution in executions] == ["attach-sources"]
    assert executions[0].findtext(f"{ns}phase") == "package"
    assert [goal.text for goal in executions[0].findall(f"{ns}goals/{ns}goal")] == ["jar-no-fork"]


def test_checkstyle_carries_the_family_maxima(generated):
    """The family's established values; a render flattened them once
    (semver adoption, 2026-11)."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()

    def props(tree, name):
        return [
            {p.get("name"): p.get("value") for p in m.iter("property")}
            for m in tree.iter("module")
            if m.get("name") == name
        ]

    profiles = {
        name: ET.parse(dst / f".config/checkstyle/{name}.xml").getroot()
        for name in ("main", "test", "testFixtures", "testIntegration")
    }
    main = profiles["main"]
    test = profiles["test"]
    # filters do not cross TreeWalker boundaries; every walker carries one
    for walker in (m for m in main.iter("module") if m.get("name") == "TreeWalker"):
        assert any(c.get("name") == "SuppressionCommentFilter" for c in walker.iter("module")), (
            "TreeWalker without SuppressionCommentFilter"
        )
    assert props(main, "LambdaBodyLength") == [{"max": "20"}]
    assert props(main, "ReturnCount") == [{"max": "3"}]
    assert props(main, "JavadocTagContinuationIndentation") == [
        {"offset": "2", "violateExecutionOnNonTightHtml": "true"}
    ]
    assert props(main, "ExecutableStatementCount") == [
        {"max": "20"},
        {"max": "10", "tokens": "LAMBDA"},
    ]
    assert props(test, "ExecutableStatementCount") == [{"max": "100"}]
    assert props(test, "LambdaBodyLength") == [{"max": "20"}]
    for name, tree in profiles.items():
        assert props(tree, "RequireThis") == [{}], f"{name}: RequireThis must validate overlaps only"
        methods = props(tree, "MethodLength")
        assert len(methods) == 1 and methods[0].get("countEmpty") == "false", (
            f"{name}: MethodLength counts blank and comment lines"
        )
        assert props(tree, "FileLength") == [], f"{name}: FileLength counts blank and comment lines"
        assert props(tree, "JavaNCSS") == [
            {"classMaximum": "200" if name == "main" else "300", "fileMaximum": "300"}
        ], name
        assert props(tree, "ParameterNumber") == [{"max": "3", "tokens": "METHOD_DEF"}], name
    assert props(main, "MethodLength") == [{"max": "25", "countEmpty": "false"}]
    assert props(profiles["testFixtures"], "MethodLength") == [{"max": "25", "countEmpty": "false"}]


def test_spotbugs_excludes_are_scoped(generated):
    """A Match with only a Bug pattern suppresses it in every class;
    exclusions must name their scope."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    ns = "{https://github.com/spotbugs/filter/3.0.0}"
    root = ET.parse(dst / ".config/spotbugs/exclude.xml").getroot()
    for match in root.iter(f"{ns}Match"):
        assert [c.tag for c in match] != [f"{ns}Bug"], "global bug suppression"


def test_ts_layout(generated):
    dst, answers = generated
    if answers["template_type"] != "typescript":
        pytest.skip()
    for rel in [
        "eslint.config.cts",
        "tsconfig.eslint.json",
        "vitest.config.ts",
        "pnpm-workspace.yaml",
        "packages/sample/package.json",
        "packages/sample/src/index.ts",
        "packages/sample/test/index.test.ts",
        "staged/.github/workflows/test.yml",
    ]:
        assert (dst / rel).exists(), f"missing ts file: {rel}"
    assert not (dst / "pom.xml").exists()
    assert not (dst / "mvnw").exists()
    # the workspace packages list is ts-only and load-bearing: pnpm -r
    # and --filter no-op without it
    assert "packages:" in (dst / "pnpm-workspace.yaml").read_text()


ESLINT_BASE_RULE_TWINS = {
    "max-params": "@typescript-eslint/max-params",
    "default-param-last": "@typescript-eslint/default-param-last",
    "no-use-before-define": "@typescript-eslint/no-use-before-define",
    "init-declarations": "@typescript-eslint/init-declarations",
    "prefer-destructuring": "@typescript-eslint/prefer-destructuring",
}


def test_eslint_disables_only_twin_base_rules(generated):
    """No rule is off anywhere in the config except the base half of a
    base/typescript-eslint twin pair; any other off disables strict rules."""
    dst, answers = generated
    if answers["template_type"] != "typescript":
        pytest.skip()
    text = (dst / "eslint.config.cts").read_text()
    off_rules = re.findall(r'"([^"\s]+)":\s*(?:"off"|0\b)', text)
    error_rules = set(re.findall(r'"(@[^"\s]+)":\s*(?:"error"|2\b|\[2|\[\s*"error")', text))
    unexpected = [rule for rule in off_rules if rule not in ESLINT_BASE_RULE_TWINS]
    assert not unexpected, f"rules off outside the twin idiom: {unexpected}"
    for base, twin in ESLINT_BASE_RULE_TWINS.items():
        if base in off_rules:
            assert twin in error_rules, f"twin not on: {twin}"


def test_eslint_carries_the_family_metrics(generated):
    """The family's metric thresholds, pinned like the checkstyle maxima;
    a render flattened those once."""
    dst, answers = generated
    if answers["template_type"] != "typescript":
        pytest.skip()
    text = (dst / "eslint.config.cts").read_text()
    metrics = {
        "complexity": r'complexity: \["error", 10\]',
        "max-classes-per-file": r'"max-classes-per-file": "error"',
        "max-depth": r'"max-depth": \["error", 3\]',
        "max-lines": r'"max-lines": \["error", \{ skipBlankLines: true, skipComments: true \}\]',
        "max-lines-per-function": r'"max-lines-per-function": \["error", \{ max: 25, skipBlankLines: true, skipComments: true \}\]',
        "max-statements": r'"max-statements": \["error", 20, \{ ignoreTopLevelFunctions: false \}\]',
    }
    for rule, pattern in metrics.items():
        assert re.search(pattern, text), f"{rule}: not on at the family value"
    ts_block = text.index("strictTypeChecked")
    for rule in metrics:
        assert text.index(rule) > ts_block, f"{rule} lives outside the typescript block"


def test_eslint_carries_the_sonarjs_parity_rules(generated):
    """NPath and BooleanExpressionComplexity exist only in sonarjs; the
    config enables the two parity rules by exception, never the plugin's
    preset, and the plugin stays a caret floor for renovate to bump."""
    dst, answers = generated
    if answers["template_type"] != "typescript":
        pytest.skip()
    text = (dst / "eslint.config.cts").read_text()
    assert '"sonarjs/cognitive-complexity": "error"' in text
    assert re.search(r'"sonarjs/expression-complexity": \["error", \{ max: 3 \}\]', text)
    assert "sonarjs.configs" not in text
    dev_deps = json.loads((dst / "package.json").read_text())["devDependencies"]
    assert "eslint-plugin-sonarjs" in dev_deps
    assert re.fullmatch(r"\^\d+\.\d+\.\d+", dev_deps["eslint-plugin-sonarjs"])


def test_config_layout(generated):
    """The config variant renders shared files and nothing build-specific."""
    dst, answers = generated
    if answers["template_type"] != "config":
        pytest.skip()
    for rel in ("pom.xml", "mvnw", ".mvn", "module", "packages"):
        assert not (dst / rel).exists(), f"config variant leaked: {rel}"
    # every render carries the pnpm hardening; config is not a workspace
    assert "packages:" not in (dst / "pnpm-workspace.yaml").read_text()
    assert not (dst / "staged/.github/workflows/test.yml").exists()
    assert (dst / ".config/git/hooks/heal.sh").exists()


def test_no_stray_variant_files_at_root(generated):
    """Variant filenames must vanish whole, not leave extension-only strays."""
    dst, _ = generated
    for stray in (".cts", ".ts", ".license"):
        assert not (dst / stray).exists(), f"stray root file: {stray}"


def test_maven_wrapper_executable(generated):
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    st = (dst / "mvnw").stat()
    assert st.st_mode & stat.S_IXUSR


def test_skeleton_suppressed(tmp_path):
    """Adopted consumers must never receive scaffold or resurrected files."""
    for answers in (JAVA_ANSWERS, ANSWERS["typescript"]):
        dst = copy_template(tmp_path / answers["template_type"], {**answers, "include_skeleton": False})
        assert not (dst / "module").exists(), "java skeleton leaked"
        assert not (dst / "packages").exists(), "ts skeleton leaked"
        assert not list(dst.rglob("Example.java"))
        assert not list(dst.rglob("ExampleTest.java"))
    java = copy_template(tmp_path / "java-x", {**JAVA_ANSWERS, "include_skeleton": False})
    pom = (java / "pom.xml").read_text()
    assert "<modules>" not in pom, "parent pom references a module that does not exist"
    ts = copy_template(tmp_path / "ts-x", {**ANSWERS["typescript"], "include_skeleton": False})
    vitest = (ts / "vitest.config.ts").read_text()
    assert "packages/" not in vitest, "vitest project rooted at a missing package"


def test_adopted_consumers_get_no_fixture_wiring(tmp_path):
    """include_skeleton=false drops the classifier wiring; lint rules stay."""
    dst = copy_template(tmp_path / "java-x", {**JAVA_ANSWERS, "include_skeleton": False})
    ns = "{http://maven.apache.org/POM/4.0.0}"
    root = ET.parse(dst / "pom.xml").getroot()

    def plugins(path):
        qualified = "/".join(f"{ns}{part}" for part in path.split("/"))
        node = root.find(qualified)
        return {p.findtext(f"{ns}artifactId"): p for p in node.findall(f"{ns}plugin")}

    def executions(plugin):
        return {e.findtext(f"{ns}id"): e for e in plugin.findall(f"{ns}executions/{ns}execution")}

    jar = executions(plugins("build/pluginManagement/plugins")["maven-jar-plugin"])
    assert "test-fixtures-jar" not in jar

    compiler = executions(plugins("build/plugins")["maven-compiler-plugin"])
    assert "test-fixtures-compile" not in compiler
    assert "test-whitebox-compile" in compiler

    build = plugins("build/plugins")
    assert "build-helper-maven-plugin" not in build
    assert set(executions(build["maven-surefire-plugin"])) == {"test-whitebox"}

    checkstyles = executions(build["maven-checkstyle-plugin"])
    location = checkstyles["checkstyle-testFixtures"].findtext(f"{ns}configuration/{ns}configLocation")
    assert location.endswith("/.config/checkstyle/testFixtures.xml")
    assert "checkstyle-test-whitebox" in checkstyles
    assert (dst / ".config/checkstyle/testFixtures.xml").exists()

    scripts = json.loads((dst / "package.json").read_text())["scripts"]
    assert "checkstyle:check@checkstyle-testFixtures" in scripts["lint:maven"]
    assert "checkstyle:check@checkstyle-test-whitebox" in scripts["lint:maven"]


def test_renders_carry_no_blank_line_scaffolding(generated):
    """False variant blocks must not leave blank lines behind."""
    dst, _ = generated
    for path in dst.rglob("*"):
        if not path.is_file() or "LICENSES" in path.parts:
            continue
        assert "\n\n\n" not in path.read_text(), f"blank scaffolding: {path.name}"


def test_renders_carry_baked_lineage_headers(generated):
    """The template bakes SPDX headers with lineage years; annotate extends.

    The ranges record when each file's expression first appeared in the
    holder's own history, so a render asserts the holder's copyright from
    the start. JSON files cannot carry comments: package.json and tsconfig
    stay annotation-covered, with the range in REUSE.toml's annotation.
    """
    dst, _ = generated
    lineage = {
        ".gitignore": "2008",
        ".editorconfig": "2013",
        ".gitattributes": "2013",
        ".prettierignore": "2021",
        ".prettierrc.yaml": "2020",
        ".lintstagedrc.cjs": "2023",
        ".envrc": "2024",
        "git-conventional-commits.yaml": "2024",
        "pyproject.toml": "2025",
        "REUSE.toml": "2024",
        ".github/renovate.json5": "2024",
        "pnpm-workspace.yaml": "2026",
        ".copier-answers.yml": "2026",
    }
    for rel, start in lineage.items():
        text = (dst / rel).read_text()
        assert re.search(rf"SPDX-FileCopyrightText: {start}(?:-\d{{4}})? Caleb Cushing", text), rel
        assert "SPDX-License-Identifier" in text, rel

    # json files carry no inline header; the annotation carries the range
    package_json = json.loads((dst / "package.json").read_text())
    assert package_json["name"] in ("sample", "@example/sample")
    assert "SPDX-FileCopyrightText" not in (dst / "package.json").read_text()
    assert "2013-2026 Caleb Cushing" in (dst / "REUSE.toml").read_text()

    # docs are documentation-licensed with their own lineage
    assert re.search(r"Copyright © 2015-\d{4}", (dst / "README.md").read_text())


def test_hooks_carry_the_consumer_header(generated):
    """Hooks are shell that people read; the license rides in the file."""
    dst, _ = generated
    # split the tags so reuse cannot read this source as SPDX expressions
    copyright_line = "# SPDX-FileCopyright" + "Text: "
    license_line = "# SPDX-License" + "-Identifier: MIT"
    lineage = {
        "commit-msg": "2024",
        "heal.sh": "2026",
        "post-checkout": "2026",
        "post-merge": "2026",
        "pre-commit": "2021",
        "pre-push": "2026",
    }
    hooks = sorted((dst / ".config/git/hooks").iterdir())
    assert hooks, "no hooks rendered"
    for path in hooks:
        lines = path.read_text().splitlines()
        assert lines[0] == "#!/bin/sh", path.name
        assert license_line in lines, path.name
        start = lineage[path.name]
        assert any(line.startswith(copyright_line + start) for line in lines), f"{path.name}: no {start} lineage header"


DUMB_HOOK = b"""#!/bin/sh

# SPDX-FileCopyrightText: 2026 Caleb Cushing
#
# SPDX-License-Identifier: MIT
[ -n "$CI" ] && exit 0

set -e
pnpm lint
"""


def test_pre_push_is_the_dumb_hook(generated):
    """Policy, not mechanism: the authoring hook, its .jinja source, and
    every render are one file, and the file runs exactly the lint
    script. read_text would mask newline drift, so the contract is
    compared as bytes. A hook without its exec bit is silently skipped
    by git, so the bit is asserted on every copy."""
    dst, _ = generated
    rendered = (dst / ".config/git/hooks/pre-push").read_bytes()
    authoring = (TEMPLATE / ".config/git/hooks/pre-push").read_bytes()
    source = (TEMPLATE / ".config/git/hooks/pre-push.jinja").read_bytes()
    assert rendered == authoring == source
    assert rendered == DUMB_HOOK
    for path in (
        dst / ".config/git/hooks/pre-push",
        TEMPLATE / ".config/git/hooks/pre-push",
        TEMPLATE / ".config/git/hooks/pre-push.jinja",
    ):
        assert path.stat().st_mode & stat.S_IXUSR, f"{path.name} lost its exec bit"


def test_hooks_carry_the_author_not_the_answered_holder(tmp_path):
    """The lineage ranges are facts about the author's history; the hooks
    carry the author's name, whatever a stray answer says."""
    dst = copy_template(tmp_path / "holder", {**ANSWERS["config"], "copyright_holder": "Sample Owner"})
    text = (dst / ".config/git/hooks/pre-commit").read_text()
    assert "Caleb Cushing" in text
    assert "Sample Owner" not in text


def test_no_license_sidecars_rendered(generated):
    """Annotate, not the template, creates .license sidecars."""
    dst, _ = generated
    assert not [p for p in dst.rglob("*.license")]


def test_answers_record_no_header_machinery(generated):
    """copyright_year and spdx_* answers no longer exist."""
    dst, _ = generated
    answers = (dst / ".copier-answers.yml").read_text()
    assert "copyright_year" not in answers
    assert "spdx_" not in answers


def test_reuse_toml_carries_no_gitmodules(generated):
    """The consumer REUSE.toml annotates exemptions, not speculative files."""
    dst, _ = generated
    assert ".gitmodules" not in (dst / "REUSE.toml").read_text()


def test_reuse_toml_annotates_python_version(generated):
    """A .python-version pin is licensed in every variant, not just java."""
    dst, _ = generated
    assert ".python-version" in (dst / "REUSE.toml").read_text()


def test_envrc_keeps_its_shebang(generated):
    """The rendered .envrc stays a shell script; shellcheck requires a shebang."""
    dst, _ = generated
    assert (dst / ".envrc").read_text().startswith("#!/bin/sh")


def test_xml_files_open_with_the_xml_declaration(generated):
    """Rendered xml keeps its declaration; annotate stamps below it."""
    dst, answers = generated
    if answers["template_type"] != "java":
        pytest.skip()
    xmls = sorted(dst.rglob("*.xml"))
    assert xmls, "expected rendered xml files"
    for path in xmls:
        rel = path.relative_to(dst)
        assert path.read_text().startswith('<?xml version="1.0" encoding="UTF-8" ?>'), f"{rel} lost its xml declaration"


def test_package_json_scope_is_answerable(tmp_path):
    """The root package name keeps its npm scope when the consumer has one."""
    dst = copy_template(tmp_path / "scoped", {**ANSWERS["config"], "npm_scope": "@xenoterracide"})
    data = json.loads((dst / "package.json").read_text())
    assert data["name"] == "@xenoterracide/sample"


def test_lintstagedrc_licenses_by_file_class(generated):
    """Config files get CC0; code files get the answered license."""
    dst, _ = generated
    content = (dst / ".lintstagedrc.cjs").read_text()
    assert (
        "const licenseCode = \"--license 'PolyForm-Small-Business-1.0.0 OR PolyForm-Noncommercial-1.0.0'\";" in content
    )
    assert "const licenseConfiguration = \"--license 'CC0-1.0' --fallback-dot-license\";" in content
    assert 'const prefix = "--copyright-prefix spdx";' in content
    assert '"*.properties"' not in content
    assert '"*.ts": run([`${reuse} ${copyright} ${prefix} ${licenseCode}`, prettier])' in content
    assert '"*.java": run([`${reuse} ${copyright} ${prefix} ${licenseCode}`, prettier])' in content
    assert '"*.{js,cjs,mjs,yml}": run([`${reuse} ${copyright} ${prefix} ${licenseScripts}`, prettier])' in content


def test_lintstagedrc_never_writes_sidecars(generated):
    """Unrecognized extensions and JSON must not reach reuse annotate."""
    dst, _ = generated
    content = (dst / ".lintstagedrc.cjs").read_text()

    # reuse does not recognise .cts; annotate --fallback-dot-license would
    # write a sidecar the inline header already covers
    assert '"*.cts": run(prettier)' in content

    # JSON cannot carry headers; REUSE.toml licenses it, not a companion
    assert '"package.json": run(prettier)' in content
    assert '"!(package).json": run(prettier)' in content


def test_lintstagedrc_stamps_the_author(tmp_path):
    """The annotate stamp carries the author, matching the authoring copy."""
    dst = copy_template(tmp_path / "holder", {**JAVA_ANSWERS, "copyright_holder": "Sample Owner"})
    content = (dst / ".lintstagedrc.cjs").read_text()
    assert "Caleb Cushing" in content
    assert "Sample Owner" not in content


def test_consumer_contribute_bootstraps_without_lockfile(generated):
    """Fresh consumers have no lockfile; precontribute must not freeze."""
    dst, _ = generated
    scripts = json.loads((dst / "package.json").read_text())["scripts"]
    assert scripts["precontribute"] == "npm run setup:corepack"
    assert "setup:pnpm" not in scripts


def test_heal_bootstraps_corepack_shims(generated):
    """corepack enable exits ENOENT without ~/.local/bin, and its shims
    land outside the default PATH; heal must create and export both."""
    dst, _ = generated
    scripts = json.loads((dst / "package.json").read_text())["scripts"]
    assert "mkdir -p" in scripts["setup:corepack"]
    heal = (dst / ".config/git/hooks/heal.sh").read_text()
    assert heal.index("mkdir -p") < heal.index("corepack enable --install-directory")
    assert 'PATH="$HOME/.local/bin:$PATH"' in heal


def test_heal_locks_user_state_and_logs_runs(generated):
    """One lock per user serializes every checkout; every run leaves a log."""
    dst, _ = generated
    heal = (dst / ".config/git/hooks/heal.sh").read_text()
    assert "state_dir=${XDG_STATE_HOME:-$HOME/.local/state}/heal" in heal
    assert "heal-$(date -u +%Y%m%dT%H%M%SZ)-$$.log" in heal
    assert 'flock -w "${HEAL_LOCK_WAIT:-300}"' in heal
    assert '"$state_dir/lock"' in heal
    assert "asdf current" in heal
    assert "asdf where" in heal
    assert "asdf plugin update --all" in heal
    assert "; log: $log" in heal
    assert "$git_dir/heal.lock" not in heal


def test_heal_is_one_file(generated):
    """Policy, not mechanism: the authoring heal, its .jinja source, and
    every render are one file, compared as bytes so no newline or
    lock-logic drift hides. A hook without its exec bit is silently
    skipped by git, so the bit is asserted on every copy."""
    dst, _ = generated
    rendered = (dst / ".config/git/hooks/heal.sh").read_bytes()
    authoring = (TEMPLATE / ".config/git/hooks/heal.sh").read_bytes()
    source = (TEMPLATE / ".config/git/hooks/heal.sh.jinja").read_bytes()
    assert rendered == authoring == source
    for path in (
        dst / ".config/git/hooks/heal.sh",
        TEMPLATE / ".config/git/hooks/heal.sh",
        TEMPLATE / ".config/git/hooks/heal.sh.jinja",
    ):
        assert path.stat().st_mode & stat.S_IXUSR, f"{path.name} lost its exec bit"


def test_heal_accepts_system_pins(tmp_path):
    """A `system` pin uses PATH binaries and has no install path; asdf
    where exits 1 for it, so the verify loop must count it met. The
    contract is execution: a stubbed asdf records its calls, and the
    retry arc must never fire."""
    repo = tmp_path / "repo"
    (repo / ".config/git/hooks").mkdir(parents=True)
    heal = TEMPLATE / ".config/git/hooks/heal.sh"
    (repo / ".config/git/hooks/heal.sh").write_text(heal.read_text())
    (repo / ".tool-versions").write_text("faketool system\n")
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "asdf").write_text(
        "#!/bin/sh\n"
        'echo "asdf $*" >>"$FAKE_LOG"\n'
        'case "$*" in\n'
        '  "where faketool system") exit 1 ;;\n'
        "  *) exit 0 ;;\n"
        "esac\n"
    )
    (stub / "asdf").chmod(0o755)
    calls = tmp_path / "calls.log"
    env = {
        **os.environ,
        # CI= simulates a developer heal: the script's guard exits before
        # the stub runs under a real CI=true, and the call log never exists.
        "CI": "",
        "PATH": f"{stub}:{os.environ['PATH']}",
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "FAKE_LOG": str(calls),
    }
    result = subprocess.run(
        ["sh", ".config/git/hooks/heal.sh"],
        check=False,
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == "", result.stderr
    made = calls.read_text()
    assert "asdf install" in made
    assert "asdf current" in made
    assert "where faketool system" not in made, "system pin probed for an install path"
    assert "plugin update" not in made, "retry arc fired for a met pin"


def test_gitattributes_catchall_leads(generated):
    """gitattributes lets later patterns win per attribute; the catch-all
    leading keeps the specialized eol rules effective."""
    dst, _ = generated
    lines = (dst / ".gitattributes").read_text().splitlines()
    patterns = [line for line in lines if line and not line.startswith("#")]
    assert patterns[0].startswith("* "), "catch-all does not lead"


def test_precommit_content(generated):
    dst, _ = generated
    content = (dst / "staged/.github/workflows/pre-commit.yml").read_text()
    assert "xenoterracide/github/.github/workflows/license.yml@" in content
    assert "shfmt.yml@" in content
    assert "shellcheck.yml@" in content


@pytest.mark.parametrize("variant", ["java", "typescript", "config"])
def test_reuse_lint(tmp_path, variant):
    """A bare render turns REUSE-compliant at the first commit.

    The hook annotates the sources via lint-staged — never the hooks
    themselves, whose rewrite under the executing shell corrupts them —
    then downloads exactly the texts the tree now references and stages
    LICENSES, so the license CI job, which lints without downloading,
    passes on the first push.
    """
    dst = copy_template(tmp_path, ANSWERS[variant])
    subprocess.run(["git", "init", "--quiet"], cwd=dst, check=True)
    subprocess.run(
        ["pnpm", "install", "--reporter=silent"],
        cwd=dst,
        check=True,
        capture_output=True,
        timeout=600,
    )
    subprocess.run(
        ["uv", "sync", "--quiet"],
        cwd=dst,
        check=True,
        capture_output=True,
        timeout=600,
    )
    subprocess.run(["git", "add", "-A"], cwd=dst, check=True)
    # CI= simulates a developer commit: the hook's guard skips it under a
    # real CI=true, where GitHub runs the checks instead of the hooks.
    subprocess.run(
        ["sh", ".config/git/hooks/pre-commit"],
        cwd=dst,
        check=True,
        capture_output=True,
        timeout=600,
        env={**os.environ, "CI": ""},
    )
    subprocess.run(["git", "add", "-A"], cwd=dst, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=verify",
            "-c",
            "user.email=verify@localhost",
            "commit",
            "-qm",
            "verify render",
        ],
        cwd=dst,
        check=True,
    )
    result = subprocess.run(
        ["uv", "run", "--frozen", "--group", "dev", "reuse", "lint"],
        cwd=dst,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, f"reuse lint failed:\n{result.stdout}\n{result.stderr}"
    # Success stays quiet: no pnpm command echoes or reuse summary.
    result = subprocess.run(
        ["pnpm", "lint:reuse"],
        cwd=dst,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "", "quiet success wrote output"
    assert not re.search(r"^\$ ", result.stderr, re.MULTILINE), "quiet success echoed commands"
    # --quiet hides errors too; lint:reuse must rerun with --lines, the
    # tiktoken-cheapest error format, so the failing file reaches the
    # developer without the plain or JSON banners.
    (dst / "unlicensed.md").write_text("missing header\n")
    result = subprocess.run(
        ["pnpm", "lint:reuse"],
        cwd=dst,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "unlicensed.md: no license identifier" in output
    assert "unlicensed.md: no copyright notice" in output
    assert "# SUMMARY" not in output
    assert "# RECOMMENDATIONS" not in output
    assert not re.search(r"^\$ ", result.stdout, re.MULTILINE), "failure echoed pnpm scripts on stdout"
    assert not re.search(r"^\$ ", result.stderr, re.MULTILINE), "failure echoed pnpm scripts on stderr"


def test_copier_runs_no_tasks():
    """The hosted Renovate app never runs trusted tasks; _tasks block it."""
    assert "\n_tasks:" not in (TEMPLATE / "copier.yaml").read_text()


def test_contribute_runs_heal_only(generated):
    """LICENSES seeding belongs to the pre-commit hook, after annotate.

    A contribute-time download cannot know the set: the code license lands
    only when lint-staged annotates source files, and a text nothing
    references fails `reuse lint` as unused.
    """
    dst, _ = generated
    scripts = json.loads((dst / "package.json").read_text())["scripts"]
    assert scripts["contribute"] == "sh .config/git/hooks/heal.sh"


def test_renovate_copier_updates_automerge_when_checks_pass(generated):
    """A conflicted copier update leaves .rej files, which fail reuse lint.

    Green checks therefore mean the update landed cleanly, so automerge is
    safe: the reject path cannot reach a merge.
    """
    dst, _ = generated
    content = (dst / ".github/renovate.json5").read_text()
    assert re.search(r'matchManagers: \["copier"\],\s*automerge: true', content), (
        "copier manager does not automerge clean updates"
    )


def test_renovate_exempts_copier_from_the_release_age_cooldown(generated):
    """The template is first-party code, tagged behind the authoring
    suite; the registry-hijack window the cooldown buys third-party
    packages cannot happen to the holder's own tags, and the hold
    parked every consumer for three days after each release."""
    dst, _ = generated
    content = (dst / ".github/renovate.json5").read_text()
    assert re.search(
        r'matchManagers: \["copier"\],[^}]*automerge: true,[^}]*minimumReleaseAge: null',
        content,
        re.DOTALL,
    ), "copier updates still age under the supply-chain cooldown"


def test_renovate_automerges_maven_wrapper_updates(generated):
    """Renovate runs the wrapper as its own manager, so a rule naming only
    "maven" leaves .mvn/wrapper bumps for a human. The automerge rule must
    list "maven-wrapper" too.
    """
    dst, _ = generated
    content = (dst / ".github/renovate.json5").read_text()
    assert re.search(
        r'matchManagers: \[[^\]]*"maven-wrapper"[^\]]*\],\s*'
        r'branchTopic: "[^"]*",\s*automerge: true',
        content,
    ), "maven-wrapper updates do not automerge"


def test_renovate_applies_a_three_day_release_cooldown(generated):
    """Day-zero releases carry most supply-chain risk. Registry
    takedowns of hijacked packages take hours, so a 3-day hold skips
    them outright. Renovate's security:minimumReleaseAge* presets use
    the same 3 days.

    Updates with no release timestamp cannot age — python-version and
    github-packages maven expose none — so timestamp-optional raises
    them instead of holding them forever.
    """
    dst, _ = generated
    content = (dst / ".github/renovate.json5").read_text()
    assert 'minimumReleaseAge: "3 days"' in content, "no 3-day cooldown"
    assert 'minimumReleaseAgeBehaviour: "timestamp-optional"' in content, (
        "updates without a release timestamp would wait forever"
    )
    assert re.search(
        r'matchUpdateTypes: \["lockFileMaintenance"\],\s*minimumReleaseAge: null',
        content,
    ), "lock file maintenance would never leave the dashboard"


def test_renovate_exempts_update_types_it_cannot_age(generated):
    """bump, lockfileUpdate, pin, replacement, and rollback carry no
    release timestamp, so Renovate cannot age them. The security
    presets disable the cooldown for them after the fact.
    """
    dst, _ = generated
    content = (dst / ".github/renovate.json5").read_text()
    assert re.search(
        r'matchUpdateTypes: \["bump", "lockfileUpdate", "pin", "replacement", "rollback"\],\s*'
        r"minimumReleaseAge: null",
        content,
    ), "update types Renovate cannot age inherit the cooldown"


def test_renovate_cooldown_matches_the_authoring_copy(generated):
    """The authoring config renders into nothing; only the template copy
    reaches consumers, and no test pins them together. Drift between the
    two strands consumers on old settings, so every cooldown line must
    hold in both.
    """
    dst, _ = generated
    rendered = (dst / ".github/renovate.json5").read_text()
    authoring = (TEMPLATE / ".github" / "renovate.json5").read_text()
    for label, content in (("rendered", rendered), ("authoring", authoring)):
        assert 'minimumReleaseAge: "3 days"' in content, f"no 3-day cooldown in the {label} copy"
        assert 'minimumReleaseAgeBehaviour: "timestamp-optional"' in content, (
            f"updates without a release timestamp would wait forever in the {label} copy"
        )
        assert 'internalChecksFilter: "strict"' in content, (
            f"young updates would land in pending branches in the {label} copy"
        )
        assert re.search(
            r'matchUpdateTypes: \["lockFileMaintenance"\],\s*minimumReleaseAge: null',
            content,
        ), f"lock file maintenance would never leave the dashboard in the {label} copy"
        assert re.search(
            r'matchUpdateTypes: \["bump", "lockfileUpdate", "pin", "replacement", "rollback"\],\s*'
            r"minimumReleaseAge: null",
            content,
        ), f"un-ageable update types inherit the cooldown in the {label} copy"


def test_pnpm_release_age_hardening_matches_the_authoring_copy(generated):
    """The rendered pnpm-workspace.yaml carries the release-age gate the
    authoring copy rides. Drift would strand consumers on pnpm's soft
    default, which installs day-0 pins and writes the bypass into a
    committable file.
    """
    dst, _ = generated
    # authoring-only build rulings never reach a render
    assert "allowBuilds" not in (dst / "pnpm-workspace.yaml").read_text()
    for label, content in (
        ("rendered", (dst / "pnpm-workspace.yaml").read_text()),
        ("authoring", (TEMPLATE / "pnpm-workspace.yaml").read_text()),
    ):
        assert "minimumReleaseAge: 1440" in content, f"no age gate in the {label} copy"
        assert "minimumReleaseAgeStrict: true" in content, (
            f"soft gate would silently bypass day-0 pins in the {label} copy"
        )
        # the key form: the comment explaining the gate names the word too
        assert "minimumReleaseAgeExclude:" not in content, f"a recorded bypass disarms the gate in the {label} copy"


def test_pnpm_reporter_is_silent(generated):
    """pnpm echoes every script line by default. Workspace config reaches
    nested pnpm calls, so pre-push prints diagnostics only."""
    dst, _ = generated
    for label, content in (
        ("rendered", (dst / "pnpm-workspace.yaml").read_text()),
        ("authoring", (TEMPLATE / "pnpm-workspace.yaml").read_text()),
    ):
        assert re.search(r"^reporter: silent$", content, re.MULTILINE), (
            f"pnpm script echoes stay on in the {label} copy"
        )


def test_renovate_configs_pass_the_renovate_validator(generated):
    """Renovate halts every PR in a repo whose config it rejects. The
    validate-renovate job checks the authoring copy, so this covers the
    renders only: they come from the jinja seed, so a broken render can
    hide behind a valid-looking source. The renovate devDependency pins
    the validator to the lockfile — a floating dlx made every run
    non-deterministic — and Renovate bumps it under the repo's release
    cooldown.
    """
    dst, _ = generated
    result = subprocess.run(
        [
            "pnpm",
            "exec",
            "renovate-config-validator",
            "--strict",
            str(dst / ".github/renovate.json5"),
        ],
        capture_output=True,
        text=True,
        timeout=600,
        cwd=TEMPLATE,
        check=False,
    )
    assert result.returncode == 0, f"rendered config failed validation:\n{result.stdout}\n{result.stderr}"


def test_renovate_dashboard_rides_the_recommended_preset(generated):
    """The pinned validator leads the hosted app's Renovate version, so
    an explicit dependencyDashboard breaks one side of the skew: the
    object form halts the older hosted app (#329), the boolean form
    fails --strict on 44.235.4+. config:recommended has enabled the
    dashboard since Renovate 26, so absence is the only setting valid
    across the whole window — a break the schema validator cannot see,
    because it checks against the pinned version, not the hosted app's.
    """
    dst, _ = generated
    copies = {
        "rendered": (dst / ".github/renovate.json5").read_text(),
        "authoring": (TEMPLATE / ".github" / "renovate.json5").read_text(),
    }
    for label, content in copies.items():
        # the key form at line start: the comment explaining the absence
        # names the word too, and its // prefix keeps it inert here
        assert not re.search(r"^\s*dependencyDashboard\s*:", content, re.MULTILINE), (
            f"explicit dependencyDashboard breaks the version skew in the {label} copy"
        )


def test_lint_is_the_pre_push_set(generated):
    """lint is what pre-push runs, pinned verbatim per variant: prettier,
    shellcheck, and reuse everywhere, eslint on typescript, checkstyle +
    spotbugs on java. tsc stays CI-owned. check inherits lint, except on
    typescript, which runs the lint set without reuse - its pnpm CI
    workflow installs no uv. Renders carry only the python they run;
    their locks are consumer-owned, and copier cannot deliver a
    dependency into them."""
    dst, answers = generated
    scripts = json.loads((dst / "package.json").read_text())["scripts"]
    lint = scripts["lint"]
    assert "pnpm lint:prettier" in lint
    assert "pnpm lint:shellcheck" in lint
    assert "lint:ruff" not in scripts
    # documented intent, implied by the exact strings below
    assert "pnpm lint:reuse" in lint
    assert "typecheck" not in lint
    assert scripts["lint:shellcheck"] == (
        "git ls-files -z -- '*.sh' '.envrc' ':(glob)**/git/hooks/*' | xargs -0 shellcheck"
    )
    if answers["template_type"] == "typescript":
        assert lint == "pnpm lint:eslint && pnpm lint:prettier && pnpm lint:shellcheck && pnpm lint:reuse"
        # no cache: entries never invalidate when imports change, and
        # type-aware rules can flag the importer - an unchanged file
        # skipping lint would miss the finding
        assert scripts["lint:eslint"] == "eslint ."
        assert ".eslintcache" in (dst / ".gitignore").read_text()
        # check tracks lint: a linter added to lint must reach the CI set,
        # which omits reuse because the pnpm workflow installs no uv
        assert scripts["check"] == (lint.replace(" && pnpm lint:reuse", "") + " && pnpm typecheck && pnpm test")
        assert scripts["verify"] == "pnpm -r build && pnpm check"
        assert "lint:reuse" not in scripts["check"]
        assert "lint:maven" not in scripts
    elif answers["template_type"] == "java":
        assert lint == "pnpm lint:prettier && pnpm lint:shellcheck && pnpm lint:maven && pnpm lint:reuse"
        assert scripts["check"] == "pnpm lint"
        assert scripts["verify"] == "pnpm lint && ./mvnw -q verify"
        # package compiles every module; skipTests keeps lint fast
        assert scripts["lint:maven"] == (
            "./mvnw -B -q --no-transfer-progress package -DskipTests"
            " checkstyle:check@checkstyle-main"
            " checkstyle:check@checkstyle-test"
            " checkstyle:check@checkstyle-test-whitebox"
            " checkstyle:check@checkstyle-testFixtures"
            " checkstyle:check@checkstyle-testIntegration"
            " spotbugs:check@spotbugs-check"
        )
        assert "lint:eslint" not in scripts
    else:
        assert lint == "pnpm lint:prettier && pnpm lint:shellcheck && pnpm lint:reuse"
        assert scripts["check"] == "pnpm lint"
        assert scripts["verify"] == "pnpm check"
        assert "lint:eslint" not in scripts
        assert "lint:maven" not in scripts
    # reuse lint lives in its own script; lint composes it. The download
    # belongs to pre-commit, which seeds and stages LICENSES.
    assert scripts["lint:reuse"] == "pnpm reuse lint --quiet || pnpm reuse lint --lines"


def test_authoring_lint_matches_the_config_variant(generated):
    """The authoring checkout is the config render plus its python
    tests: its lint is the config set with a ruff segment, and its
    dev-group python extras never reach a render. Drift in the shared
    parts strands the authoring repo; python tooling in a render would
    break every consumer's lock, which copier cannot deliver."""
    dst, answers = generated
    if answers["template_type"] != "config":
        pytest.skip()
    authoring = json.loads((TEMPLATE / "package.json").read_text())["scripts"]
    rendered = json.loads((dst / "package.json").read_text())["scripts"]
    assert rendered["lint"] == authoring["lint"].replace("pnpm lint:ruff && ", "")
    assert authoring["lint:shellcheck"] == rendered["lint:shellcheck"]
    assert authoring["lint:reuse"] == rendered["lint:reuse"] == "pnpm reuse lint --quiet || pnpm reuse lint --lines"
    assert authoring["lint:ruff"] == (
        "uv run --frozen --group dev ruff check --quiet . && uv run --frozen --group dev ruff format --check --quiet ."
    )
    assert "lint:ruff" not in rendered


def test_tool_versions_pins_shellcheck(generated):
    """lint:shellcheck runs on every push; an unpinned binary turns a
    fresh machine's first push into a missing-tool failure."""
    dst, _ = generated
    assert re.search(r"^shellcheck \d", (dst / ".tool-versions").read_text(), re.MULTILINE)


def test_renovate_manager_file_patterns_are_regex_wrapped(generated):
    """managerFilePatterns takes glob and regex; only the /.../ wrapper
    marks a pattern as regex. An unwrapped regex reads as a glob that
    matches nothing, which killed the copyright-year manager in every
    strand without any error.
    """
    dst, _ = generated
    copies = {
        "rendered": (dst / ".github/renovate.json5").read_text(),
        "authoring": (TEMPLATE / ".github/renovate.json5").read_text(),
    }
    for label, content in copies.items():
        # bound on the closing bracket-comma: a bare ] appears inside the
        # [^/] character class of the hook pattern itself; the trailing
        # comma and double quotes the parse relies on are prettier's
        # formatting of these files
        blocks = re.findall(r"managerFilePatterns:\s*\[(.*?)\],", content, re.DOTALL)
        assert blocks, f"no managerFilePatterns in the {label} copy"
        for block in blocks:
            entries = re.findall(r'"((?:[^"\\]|\\.)*)"', block)
            assert entries, f"empty managerFilePatterns in the {label} copy"
            for entry in entries:
                assert entry.startswith("/") and entry.endswith("/"), f"unwrapped pattern in the {label} copy: {entry}"
