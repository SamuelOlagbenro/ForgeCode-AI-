import pytest

from forgecode.runtime.command_validator import (
    CommandValidationError,
    CommandValidator,
)


@pytest.mark.parametrize(
    "command",
    [
        ["python", "main.py"],
        ["python3", "tests/test_example.py"],
        ["python", "-m", "pytest", "-q"],
        ["python", "-m", "compileall", "forgecode"],
        ["python", "-m", "unittest"],
        ["pytest", "-q"],
        ["ruff", "check", "forgecode"],
        ["ruff", "format", "forgecode"],
    ],
)
def test_accepts_allowlisted_commands(command):
    result = CommandValidator.validate(command)
    assert result == tuple(command)


@pytest.mark.parametrize(
    "command",
    [
        [],
        ["bash", "-c", "whoami"],
        ["sh", "-c", "whoami"],
        ["powershell", "Get-Process"],
        ["cmd", "/c", "whoami"],
        ["docker", "run", "hello-world"],
        ["python", "-c", "print('hello')"],
        ["python", "-m", "pip", "install", "requests"],
        ["python", "../outside.py"],
        ["python", "..\\outside.py"],
        ["python", "C:\\Windows\\system32\\test.py"],
        ["python", "/etc/passwd.py"],
        ["python", "main.txt"],
        ["/usr/bin/python", "main.py"],
        ["ruff", "check", "--watch"],
    ],
)
def test_rejects_disallowed_commands(command):
    with pytest.raises(CommandValidationError):
        CommandValidator.validate(command)


@pytest.mark.parametrize(
    "command",
    [
        ["python", ""],
        ["python", "main.py\nwhoami"],
        ["python", "main.py\x00"],
    ],
)
def test_rejects_empty_or_control_character_arguments(command):
    with pytest.raises(CommandValidationError):
        CommandValidator.validate(command)


def test_rejects_more_than_64_arguments():
    command = ["pytest"] + ["test.py"] * 64

    with pytest.raises(CommandValidationError):
        CommandValidator.validate(command)


def test_rejects_oversized_argument():
    command = ["pytest", "a" * 4097]

    with pytest.raises(CommandValidationError):
        CommandValidator.validate(command)


def test_rejects_excessive_total_command_length():
    command = ["pytest", "a" * 4096, "b" * 4096]

    with pytest.raises(CommandValidationError):
        CommandValidator.validate(command)
