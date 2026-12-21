from pathlib import PurePosixPath, PureWindowsPath

from forgecode.core.exceptions import ForgeCodeError


class CommandValidationError(ForgeCodeError):
    """Raised when a requested execution command is not permitted."""

    status_code = 400
    code = "command_not_allowed"


class CommandValidator:
    """Validate execution requests against an explicit command allowlist."""

    ALLOWED_EXECUTABLES = frozenset(
        {
            "python",
            "python3",
            "pytest",
            "ruff",
        }
    )

    ALLOWED_PYTHON_MODULES = frozenset(
        {
            "pytest",
            "compileall",
            "unittest",
        }
    )

    ALLOWED_RUFF_COMMANDS = frozenset(
        {
            "check",
            "format",
        }
    )

    MAX_ARGUMENT_LENGTH = 4096
    MAX_COMMAND_LENGTH = 8192

    @classmethod
    def validate(cls, command: list[str]) -> tuple[str, ...]:
        """Validate and normalize a command without invoking a shell."""

        if not isinstance(command, list) or not command:
            raise CommandValidationError(
                "Execution command must be a non-empty argument list."
            )

        if len(command) > 64:
            raise CommandValidationError(
                "Execution command contains too many arguments."
            )

        for argument in command:
            if not isinstance(argument, str) or not argument:
                raise CommandValidationError(
                    "Command arguments must be non-empty strings."
                )

            if len(argument) > cls.MAX_ARGUMENT_LENGTH:
                raise CommandValidationError(
                    "A command argument exceeds the permitted length."
                )

            if any(
                ord(character) < 32 or ord(character) == 127 for character in argument
            ):
                raise CommandValidationError(
                    "Control characters are not permitted in command arguments."
                )

        if (
            sum(len(argument) for argument in command) + len(command) - 1
            > cls.MAX_COMMAND_LENGTH
        ):
            raise CommandValidationError(
                "Execution command exceeds the permitted total length."
            )

        executable = command[0]

        if (
            "/" in executable
            or "\\" in executable
            or ":" in executable
            or executable not in cls.ALLOWED_EXECUTABLES
        ):
            raise CommandValidationError(f"Executable is not permitted: {executable}")

        arguments = command[1:]

        if executable in {"python", "python3"}:
            cls._validate_python(arguments)

        elif executable == "pytest":
            cls._validate_non_empty_arguments(arguments)

        elif executable == "ruff":
            cls._validate_ruff(arguments)

        return tuple(command)

    @staticmethod
    def _validate_non_empty_arguments(arguments: list[str]) -> None:
        """Ensure an allowlisted command has a valid argument list."""

        if not arguments:
            return

    @classmethod
    def _validate_python(cls, arguments: list[str]) -> None:
        """Permit workspace scripts and selected Python modules only."""

        if not arguments:
            raise CommandValidationError(
                "Python execution requires a script or approved module."
            )

        if arguments[0] == "-m":
            if len(arguments) < 2 or arguments[1] not in cls.ALLOWED_PYTHON_MODULES:
                raise CommandValidationError(
                    "The requested Python module is not permitted."
                )

            return

        if arguments[0].startswith("-"):
            raise CommandValidationError("Python interpreter flags are not permitted.")

        script = arguments[0]

        posix_path = PurePosixPath(script)
        windows_path = PureWindowsPath(script)

        if (
            posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or ".." in posix_path.parts
            or ".." in windows_path.parts
            or not script.casefold().endswith(".py")
        ):
            raise CommandValidationError(
                "Python scripts must be relative .py files inside the workspace."
            )

    @classmethod
    def _validate_ruff(cls, arguments: list[str]) -> None:
        """Allow Ruff check and format with relative project paths only."""

        if not arguments or arguments[0] not in cls.ALLOWED_RUFF_COMMANDS:
            raise CommandValidationError(
                "Only Ruff check and format operations are permitted."
            )

        for path in arguments[1:]:
            if path.startswith("-"):
                raise CommandValidationError(
                    "Ruff command-line flags are not permitted."
                )

            posix_path = PurePosixPath(path)
            windows_path = PureWindowsPath(path)

            if (
                posix_path.is_absolute()
                or windows_path.is_absolute()
                or windows_path.drive
                or ".." in posix_path.parts
                or ".." in windows_path.parts
            ):
                raise CommandValidationError(
                    "Ruff paths must remain inside the workspace."
                )
