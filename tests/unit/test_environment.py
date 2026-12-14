from importlib.metadata import version


def test_required_dependencies_are_installed() -> None:
    """Verify critical application dependencies are installed."""

    required_packages = [
        "fastapi",
        "langgraph",
        "openai",
        "pydantic",
        "pytest",
    ]

    for package in required_packages:
        assert version(package), f"{package} is not installed."
