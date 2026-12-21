from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import PurePosixPath

from forgecode.repository.indexer import RepositoryFile

LANGUAGE_BY_EXTENSION = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".h": "C/C++",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
}

MANIFEST_FILES = {
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "Pipfile",
    "Pipfile.lock",
    "poetry.lock",
    "uv.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.toml",
    "Cargo.lock",
    "go.mod",
    "go.sum",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Gemfile",
    "Gemfile.lock",
}

ENTRYPOINT_FILES = {
    "main.py",
    "app.py",
    "manage.py",
    "server.py",
    "main.js",
    "main.ts",
    "index.js",
    "index.ts",
    "index.html",
    "main.go",
    "main.rs",
    "Program.cs",
}

FRAMEWORK_CONFIGS = {
    "manage.py": "Django",
    "next.config.js": "Next.js",
    "next.config.mjs": "Next.js",
    "next.config.ts": "Next.js",
    "nuxt.config.js": "Nuxt",
    "nuxt.config.ts": "Nuxt",
    "angular.json": "Angular",
    "vite.config.js": "Vite",
    "vite.config.ts": "Vite",
    "svelte.config.js": "Svelte",
    "astro.config.mjs": "Astro",
    "astro.config.ts": "Astro",
}


@dataclass(frozen=True)
class RepositorySummary:
    """Structured overview of repository contents."""

    total_files: int
    total_size_bytes: int
    languages: dict[str, int]
    top_level_directories: list[str]
    manifest_files: list[str]
    entrypoint_candidates: list[str]
    framework_markers: list[str]


class RepositoryAnalyzer:
    """Analyze repository structure using indexed file metadata."""

    def __init__(self, files: list[RepositoryFile]) -> None:
        self.files = files

    def analyze(self) -> RepositorySummary:
        """Generate a deterministic summary of the repository."""

        languages: dict[str, int] = {}
        directories: set[str] = set()
        manifests: list[str] = []
        entrypoints: list[str] = []
        frameworks: set[str] = set()

        total_size = 0

        for file in self.files:
            path = PurePosixPath(file.path)
            filename = path.name

            total_size += file.size_bytes

            language = LANGUAGE_BY_EXTENSION.get(file.extension.lower())

            if language is not None:
                languages[language] = languages.get(language, 0) + 1

            if len(path.parts) > 1:
                directories.add(path.parts[0])

            if filename in MANIFEST_FILES:
                manifests.append(file.path)

            if filename in ENTRYPOINT_FILES:
                entrypoints.append(file.path)

            framework = FRAMEWORK_CONFIGS.get(filename)

            if framework is not None:
                frameworks.add(framework)

        return RepositorySummary(
            total_files=len(self.files),
            total_size_bytes=total_size,
            languages=dict(sorted(languages.items())),
            top_level_directories=sorted(directories),
            manifest_files=sorted(manifests),
            entrypoint_candidates=sorted(entrypoints),
            framework_markers=sorted(frameworks),
        )

    def to_dict(self) -> dict[str, object]:
        """Return the repository analysis as a dictionary."""

        return asdict(self.analyze())
