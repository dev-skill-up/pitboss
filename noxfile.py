import functools
import os
import re
import subprocess
import tempfile

import nox

nox.options.envdir = "build/nox"
nox.options.sessions = ["lint", "tests", "branches", "mypy", "docs", "dry_release"]

VERSIONS = ["3.12", "3.13", "3.14"]

PUBLISH_ACTION = "pypa/gh-action-pypi-publish"
# The interpreter the publish action uploads with (its Docker base image).
# Committed so nox can select it before the session runs, but verified
# against the pinned action at runtime (_verify_publish_python) so it cannot
# silently drift. The dry_release row in pr-main.yml must use this version
# too, or nox's --python filter fails the job.
PUBLISH_PYTHON = "3.13"
# The git objects that lead from the pinned commit to PUBLISH_FILES, so they are
# read with no network. Git names an object by its content's hash, so what is found
# under the pinned sha is what that commit holds. When the pin in release.yml moves,
# run `nox -s refresh_publish_action` and commit the pack.
PUBLISH_PACK = os.path.join(os.path.dirname(__file__), ".github", "publish-action.pack")
PUBLISH_FILES = ["Dockerfile", "requirements/runtime.txt"]


def _publish_action_sha():
    workflow = os.path.join(
        os.path.dirname(__file__), ".github", "workflows", "release.yml"
    )
    with open(workflow, encoding="utf-8") as stream:
        pattern = re.escape(PUBLISH_ACTION) + r"@([0-9a-f]{40})"
        match = re.search(pattern, stream.read())
    return match.group(1)


def _git(store, *args, **kwargs):
    command = ["git", "--git-dir", store, *args]
    return subprocess.run(command, check=True, **kwargs).stdout


def _publish_action_file(sha, path):
    with tempfile.TemporaryDirectory() as store, open(PUBLISH_PACK, "rb") as pack:
        _git(store, "init", "--quiet", "--bare")
        _git(store, "unpack-objects", "-q", stdin=pack)
        blob = _git(store, "cat-file", "blob", f"{sha}:{path}", stdout=subprocess.PIPE)
    return blob.decode()


def _verify_publish_python(sha, read_file):
    dockerfile = read_file(sha, "Dockerfile")
    match = re.search(r"^FROM python:(\d+\.\d+)", dockerfile, re.MULTILINE)
    found = match.group(1) if match else None
    if found != PUBLISH_PYTHON:
        raise ValueError(
            f"{PUBLISH_ACTION}@{sha} uploads on Python {found}, but "
            f"PUBLISH_PYTHON is {PUBLISH_PYTHON}. Update PUBLISH_PYTHON and "
            "the dry_release row in pr-main.yml to match the pinned action."
        )


def _publish_twine_requirement(sha, read_file):
    runtime = read_file(sha, "requirements/runtime.txt")
    return re.search(r"^twine==\S+", runtime, re.MULTILINE).group(0)


@nox.session(python=VERSIONS)
def tests(session):
    tmpdir = session.create_tmp()
    session.install("-r", "requirements-tests.txt")
    session.install("-e", ".")
    tests = session.posargs or ["pitboss.tests"]
    session.run(
        "coverage",
        "run",
        "--branch",
        "--source=pitboss",
        "-m",
        "virtue",
        *tests,
        env=dict(COVERAGE_FILE=os.path.join(tmpdir, "coverage"), TMPDIR=tmpdir),
    )
    fail_under = "--fail-under=100"
    session.run(
        "coverage",
        "report",
        fail_under,
        "--show-missing",
        "--skip-covered",
        env=dict(COVERAGE_FILE=os.path.join(tmpdir, "coverage")),
    )


@nox.session(python=VERSIONS[-1])
def build(session):
    session.install("build")
    session.run("python", "-m", "build", "--wheel")


@nox.session(python=PUBLISH_PYTHON)
def dry_release(session):
    """Build sdist and wheel and validate them with the publish toolchain.

    Runs on the same Python and twine the pinned publish action uploads
    with, so anything the real upload would reject fails here first.
    """
    sha = _publish_action_sha()
    _verify_publish_python(sha, _publish_action_file)
    output = os.path.abspath(os.path.join(session.create_tmp(), "dist"))
    twine = _publish_twine_requirement(sha, _publish_action_file)
    session.install("build", twine)
    session.run("python", "-m", "build", "--outdir", output)
    files = sorted(os.path.join(output, name) for name in os.listdir(output))
    session.run("twine", "check", "--strict", *files)


@nox.session(python=VERSIONS[-1])
def lint(session):
    files = ["src/", "noxfile.py"]
    session.install("-r", "requirements-lint.txt")
    session.install("-e", ".")
    session.run("black", "--check", "--diff", *files)
    session.run(
        "python",
        "-m",
        "stolid",
        "--max-line-length=88",
        "--style=google",
        "--skip-checking-short-docstrings=False",
        "--arg-type-hints-in-docstring=False",
        "--check-return-types=False",
        "--check-yield-types=False",
        "src/",
    )


@nox.session(python=VERSIONS[-1])
def mypy(session):
    session.install("-r", "requirements-mypy.txt")
    session.install("-r", "requirements-tests.txt")
    session.install("-e", ".")
    session.run(
        "mypy",
        "--strict",
        "--disallow-any-explicit",
        "src/",
    )


@nox.session(python=VERSIONS[-1])
def docs(session):
    """Build the documentation."""
    output_dir = os.path.abspath(os.path.join(session.create_tmp(), "output"))
    doctrees, html = map(
        functools.partial(os.path.join, output_dir), ["doctrees", "html"]
    )
    session.run("rm", "-rf", output_dir, external=True)
    session.install("-r", "requirements-docs.txt")
    session.install("-e", ".")
    sphinx = ["sphinx-build", "-b", "html", "-W", "-d", doctrees, ".", html]
    session.cd("doc")
    session.run(*sphinx)


@nox.session(python=VERSIONS[-1])
def refresh_deps(session):
    """Refresh the requirements-*.txt files"""
    session.install("pip-tools")
    for deps in ["tests", "docs", "lint", "mypy"]:
        session.run(
            "pip-compile",
            "--upgrade",
            "--extra",
            deps,
            "pyproject.toml",
            "--output-file",
            f"requirements-{deps}.txt",
        )


@nox.session(venv_backend="none")
def refresh_publish_action(session):
    """Write the pack of the publish action's files at the commit release.yml pins."""
    sha = _publish_action_sha()
    url = f"https://github.com/{PUBLISH_ACTION}"
    listing = ["rev-list", "--objects", "--no-object-names", "--no-walk", sha, "--"]
    with tempfile.TemporaryDirectory() as store, open(PUBLISH_PACK, "wb") as pack:
        _git(store, "init", "--quiet", "--bare")
        _git(store, "fetch", "--quiet", "--depth=1", url, sha)
        names = _git(store, *listing, *PUBLISH_FILES, stdout=subprocess.PIPE)
        _git(store, "pack-objects", "--quiet", "--stdout", input=names, stdout=pack)


@nox.session(python=VERSIONS[-1])
def branches(session):
    """Count the conditionals of the action layer: it must print 0."""
    session.install("-e", ".")
    session.run("python", "scripts/count_branches.py")
