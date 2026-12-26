"""Nox tool configuration file.

Nox is Tox tool replacement.
"""

import shutil
from pathlib import Path

import nox

nox.options.sessions = "latest", "lint", "documentation_tests"
# uv is optional, but it makes the full support matrix several times faster
nox.options.default_venv_backend = "uv|virtualenv"

PYTHON_VERSIONS = ["3.8", "3.9", "3.10", "3.11", "3.12", "3.13", "3.14", "3.15"]
FLASK_VERSIONS = ["==1.1.4", "==2.0.3", "==2.3.3", ">=3.0.0"]
MONGOENGINE_VERSIONS = ["==0.21.0", "==0.23.1", "==0.28.2", ">=0.29.1"]
MONGODB_VERSIONS = ["5.0", "6.0", "7.0", "8.0", "9.0"]


def skip_unsupported(session, flask, mongoengine):
    """Skip combinations that do not work because of dependencies, not because of us."""
    if session.python in ["3.8", "3.9", "3.10", "3.11"]:
        return
    if flask in ["==1.1.4", "==2.0.3"]:
        session.skip("Werkzeug version for this Flask does not support Python >= 3.12")
    if mongoengine in ["==0.21.0", "==0.23.1"]:
        session.skip(
            "This mongoengine needs PyMongo 3, not supported by Python >= 3.12"
        )


def base_install(session, flask, mongoengine, toolbar, wtf):
    """Create basic environment setup for tests and linting."""
    pymongo = []
    if mongoengine == "==0.28.2":
        # Mongoengine before 0.29.1 cannot be imported with newer PyMongo versions.
        pymongo = ["pymongo<4.9"]

    if toolbar and wtf:
        extra = "wtf,toolbar,"
    elif toolbar:
        extra = "toolbar,"
    elif wtf:
        extra = "wtf,"
    else:
        extra = ""

    if flask == "==1.1.4":
        session.install(
            f"Flask{flask}",
            f"mongoengine{mongoengine}",
            *pymongo,
            "-e",
            f".[{extra}legacy,legacy-dev]",
        )
    elif flask == "==2.0.3":
        session.install(
            f"Flask{flask}",
            f"mongoengine{mongoengine}",
            *pymongo,
            "werkzeug==2.2.3",
            "-e",
            f".[{extra}dev]",
        )
    else:
        session.install(
            f"Flask{flask}",
            f"mongoengine{mongoengine}",
            *pymongo,
            "-e",
            f".[{extra}dev]",
        )
    return session


@nox.session(python="3.10")
def lint(session):
    """Run linting check locally."""
    session.install("pre-commit")
    session.run("pre-commit", "run", "-a")


@nox.session(python=PYTHON_VERSIONS)
@nox.parametrize("flask", FLASK_VERSIONS)
@nox.parametrize("mongoengine", MONGOENGINE_VERSIONS)
@nox.parametrize("toolbar", [True, False])
@nox.parametrize("wtf", [True, False])
def ci_cd_tests(session, flask, mongoengine, toolbar, wtf):
    """Run test suite with pytest into ci_cd (no docker)."""
    skip_unsupported(session, flask, mongoengine)
    session = base_install(session, flask, mongoengine, toolbar, wtf)
    session.run("pytest", *session.posargs)


def _run_in_docker(session, db_version="8.0"):
    session.run(
        "docker",
        "run",
        "--name",
        "nox_docker_test",
        "-p",
        "27017:27017",
        "-d",
        f"mongo:{db_version}",
        external=True,
    )
    try:
        session.run("pytest", *session.posargs)
    finally:
        session.run_always("docker", "rm", "-fv", "nox_docker_test", external=True)


@nox.session(python=PYTHON_VERSIONS)
@nox.parametrize("flask", FLASK_VERSIONS)
@nox.parametrize("mongoengine", MONGOENGINE_VERSIONS)
@nox.parametrize("toolbar", [True, False])
@nox.parametrize("wtf", [True, False])
@nox.parametrize("db_version", MONGODB_VERSIONS)
def full_tests(session, flask, mongoengine, toolbar, wtf, db_version):
    """Run tests locally with docker and complete support matrix."""
    skip_unsupported(session, flask, mongoengine)
    session = base_install(session, flask, mongoengine, toolbar, wtf)
    _run_in_docker(session, db_version)


@nox.session(python=PYTHON_VERSIONS)
@nox.parametrize("toolbar", [True, False])
@nox.parametrize("wtf", [True, False])
@nox.parametrize("db_version", MONGODB_VERSIONS)
def latest(session, toolbar, wtf, db_version):
    """Run minimum tests for checking minimum code quality."""
    flask = ">=3.0.0"
    mongoengine = ">=0.29.1"
    session = base_install(session, flask, mongoengine, toolbar, wtf)
    if session.interactive:
        _run_in_docker(session, db_version)
    else:
        session.run("pytest", *session.posargs)


@nox.session(python="3.10")
def documentation_tests(session):
    """Run documentation tests."""
    return docs(session, batch_run=True)


@nox.session(python="3.10")
def docs(session, batch_run: bool = False):
    """Build the documentation or serve documentation interactively."""
    shutil.rmtree(Path("docs").joinpath("_build"), ignore_errors=True)
    session.install("-r", "docs/requirements.txt")
    session.install("-e", ".[wtf,toolbar]")
    session.cd("docs")
    sphinx_args = ["-b", "html", "-W", ".", "_build/html"]

    if not session.interactive or batch_run:
        sphinx_cmd = "sphinx-build"
    else:
        sphinx_cmd = "sphinx-autobuild"
        sphinx_args.extend(
            [
                "--open-browser",
                "--port",
                "9812",
                "--watch",
                "../*.md",
                "--watch",
                "../*.rst",
                "--watch",
                "../*.py",
                "--watch",
                "../flask_mongoengine",
            ]
        )

    session.run(sphinx_cmd, *sphinx_args)
