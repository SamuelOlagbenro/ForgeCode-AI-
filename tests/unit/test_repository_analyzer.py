from forgecode.repository.analyzer import RepositoryAnalyzer
from forgecode.repository.indexer import RepositoryFile


def test_analyzer_counts_programming_languages() -> None:
    files = [
        RepositoryFile("main.py", ".py", 100),
        RepositoryFile("app.py", ".py", 150),
        RepositoryFile("src/index.ts", ".ts", 200),
        RepositoryFile("web/app.js", ".js", 300),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.languages == {
        "JavaScript": 1,
        "Python": 2,
        "TypeScript": 1,
    }


def test_analyzer_identifies_manifest_files() -> None:
    files = [
        RepositoryFile("pyproject.toml", ".toml", 100),
        RepositoryFile("requirements.txt", ".txt", 80),
        RepositoryFile("package.json", ".json", 120),
        RepositoryFile("src/main.py", ".py", 200),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.manifest_files == [
        "package.json",
        "pyproject.toml",
        "requirements.txt",
    ]


def test_analyzer_identifies_entrypoint_candidates() -> None:
    files = [
        RepositoryFile("main.py", ".py", 100),
        RepositoryFile("src/app.py", ".py", 150),
        RepositoryFile("tests/test_main.py", ".py", 200),
        RepositoryFile("README.md", ".md", 300),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.entrypoint_candidates == [
        "main.py",
        "src/app.py",
    ]


def test_analyzer_identifies_framework_markers() -> None:
    files = [
        RepositoryFile("manage.py", ".py", 100),
        RepositoryFile("next.config.ts", ".ts", 150),
        RepositoryFile("vite.config.js", ".js", 200),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.framework_markers == [
        "Django",
        "Next.js",
        "Vite",
    ]


def test_analyzer_identifies_top_level_directories() -> None:
    files = [
        RepositoryFile("forgecode/agent/main.py", ".py", 100),
        RepositoryFile("forgecode/api/app.py", ".py", 150),
        RepositoryFile("tests/unit/test_main.py", ".py", 200),
        RepositoryFile("README.md", ".md", 300),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.top_level_directories == [
        "forgecode",
        "tests",
    ]


def test_analyzer_calculates_repository_totals() -> None:
    files = [
        RepositoryFile("main.py", ".py", 100),
        RepositoryFile("README.md", ".md", 200),
        RepositoryFile("src/app.py", ".py", 300),
    ]

    summary = RepositoryAnalyzer(files).analyze()

    assert summary.total_files == 3
    assert summary.total_size_bytes == 600


def test_analyzer_handles_empty_repository() -> None:
    summary = RepositoryAnalyzer([]).analyze()

    assert summary.total_files == 0
    assert summary.total_size_bytes == 0
    assert summary.languages == {}
    assert summary.top_level_directories == []
    assert summary.manifest_files == []
    assert summary.entrypoint_candidates == []
    assert summary.framework_markers == []


def test_analyzer_to_dict_returns_summary() -> None:
    files = [
        RepositoryFile("main.py", ".py", 100),
    ]

    result = RepositoryAnalyzer(files).to_dict()

    assert result["total_files"] == 1
    assert result["total_size_bytes"] == 100
    assert result["languages"] == {"Python": 1}
