from pathlib import Path

from forgecode.agent.failure_context import FailureContextBuilder
from forgecode.repository.source_reader import RepositorySourceReader


def test_failure_context_includes_local_modules_imported_by_failed_test(
    tmp_path: Path,
) -> None:
    """Assertion failures still expose implementation sources via static imports."""

    package = tmp_path / "myapp"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    implementation = package / "service.py"
    implementation.write_text(
        "def calculate_total():\n    return 1\n",
        encoding="utf-8",
    )

    tests = tmp_path / "tests"
    tests.mkdir()
    test_file = tests / "test_service.py"
    test_file.write_text(
        "from myapp.service import calculate_total\n\n"
        "def test_calculate_total():\n"
        "    assert calculate_total() == 2\n",
        encoding="utf-8",
    )

    builder = FailureContextBuilder(RepositorySourceReader(tmp_path))
    context = builder.build(
        {
            "status": "analyzed",
            "summary": "One assertion failure.",
            "findings": [
                {
                    "test_id": "tests/test_service.py::test_calculate_total",
                    "category": "assertion",
                    "recommended_investigation": "Inspect the calculation.",
                }
            ],
        }
    )

    assert context.relevant_source_files["tests/test_service.py"]
    assert "myapp/service.py" in context.relevant_source_files
    assert "return 1" in context.relevant_source_files["myapp/service.py"]


def test_import_discovery_does_not_read_outside_workspace(
    tmp_path: Path,
) -> None:
    """A symlink or traversal-like import target cannot escape the workspace."""

    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_service.py").write_text(
        "from ..outside import secret\n",
        encoding="utf-8",
    )

    builder = FailureContextBuilder(RepositorySourceReader(tmp_path))
    paths = builder._discover_local_import_paths(["tests/test_service.py"])

    assert "../outside.py" not in paths
    assert all(not path.startswith("..") for path in paths)


def test_import_candidate_limit_is_enforced(tmp_path: Path) -> None:
    package = tmp_path / "myapp"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "service.py").write_text("VALUE = 1\n", encoding="utf-8")

    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_service.py").write_text(
        "import myapp.service\n",
        encoding="utf-8",
    )

    builder = FailureContextBuilder(
        RepositorySourceReader(tmp_path),
        max_import_candidates=1,
    )
    paths = builder._discover_local_import_paths(["tests/test_service.py"])

    assert len(paths) <= 1


def test_failure_context_uses_source_paths_from_traceback_analysis(
    tmp_path: Path,
) -> None:
    package = tmp_path / "myapp"
    package.mkdir()
    implementation = package / "service.py"
    implementation.write_text(
        "def run():\n    raise RuntimeError()\n",
        encoding="utf-8",
    )

    builder = FailureContextBuilder(RepositorySourceReader(tmp_path))
    context = builder.build(
        {
            "status": "analyzed",
            "summary": "One runtime failure.",
            "findings": [
                {
                    "test_id": "tests/test_service.py::test_run",
                    "category": "runtime",
                    "recommended_investigation": "Inspect the runtime frame.",
                    "source_paths": ["myapp/service.py", "../outside.py"],
                }
            ],
        }
    )

    assert "myapp/service.py" in context.relevant_source_files
    assert "../outside.py" not in context.relevant_source_files
    # The missing test path must not prevent usable implementation context.
    assert "tests/test_service.py" in context.omitted_paths
