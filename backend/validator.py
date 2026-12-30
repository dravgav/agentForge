from __future__ import annotations

import json
import subprocess
import uuid

from dataclasses import dataclass, asdict
from pathlib import Path


DOCKER_IMAGE = "ghcr.io/astral-sh/uv:python3.13-bookworm-slim"

PREFLIGHT_TIMEOUT = 15
TEST_TIMEOUT = 300
SMOKE_TIMEOUT = 600


class DockerUnavailableError(RuntimeError):
    pass


@dataclass
class TestSuiteResult:
    name: str
    passed: bool = False
    tests_run: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    reason: str = ""


@dataclass
class SmokeTestResult:
    passed: bool = False
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    reason: str = ""


@dataclass
class ValidationResult:
    passed: bool = False

    tests_run: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0

    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    reason: str = ""

    backend: TestSuiteResult | None = None
    integration: TestSuiteResult | None = None
    smoke: SmokeTestResult | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def check_docker_available() -> None:
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=PREFLIGHT_TIMEOUT,
            check=False,
        )

    except FileNotFoundError as exc:
        raise DockerUnavailableError(
            "Docker is not installed or is not on PATH."
        ) from exc

    except subprocess.TimeoutExpired as exc:
        raise DockerUnavailableError(
            "Docker preflight check timed out."
        ) from exc

    except OSError as exc:
        raise DockerUnavailableError(
            f"Docker could not be executed: {exc}"
        ) from exc

    if result.returncode != 0:
        raise DockerUnavailableError(
            f"Docker is unavailable: {result.stderr.strip()}"
        )


# Trusted test execution harness.
# Executed inside Docker.
TEST_RUNNER = """
import json
import sys
import unittest

filename = sys.argv[1]

suite = unittest.defaultTestLoader.discover(
    start_dir=".",
    pattern=filename,
)

runner = unittest.TextTestRunner(verbosity=2)
result = runner.run(suite)

summary = {
    "tests_run": result.testsRun,
    "failures": len(result.failures),
    "errors": len(result.errors),
    "skipped": len(result.skipped),
    "expected_failures": len(result.expectedFailures),
    "unexpected_successes": len(result.unexpectedSuccesses),
}

print(
    "AGENTFORGE_TEST_RESULT:" + json.dumps(summary),
    flush=True,
)

passed = (
    result.testsRun > 0
    and result.wasSuccessful()
    and not result.skipped
    and not result.expectedFailures
)

sys.exit(0 if passed else 1)
"""


# Independent application startup harness.
SMOKE_RUNNER = """
import json
import urllib.request

print("[Smoke] Importing Gradio...", flush=True)
import gradio as gr

print("[Smoke] Importing application...", flush=True)
from app import create_demo

print("[Smoke] Constructing application...", flush=True)
demo = create_demo()

try:
    if not isinstance(demo, gr.Blocks):
        raise TypeError(
            "create_demo() must return a gr.Blocks instance."
        )

    print("[Smoke] Starting Gradio server...", flush=True)

    _, url, _ = demo.launch(
        server_name="127.0.0.1",
        share=False,
        prevent_thread_lock=True,
        quiet=True,
        show_error=True,
    )

    print(
        f"[Smoke] Gradio server started at {url}",
        flush=True,
    )

    print("[Smoke] Checking HTTP response...", flush=True)

    with urllib.request.urlopen(
        url,
        timeout=15,
    ) as response:

        if response.status != 200:
            raise RuntimeError(
                f"Unexpected HTTP status: {response.status}"
            )

    print("[Smoke] HTTP check passed.", flush=True)

finally:
    if isinstance(demo, gr.Blocks):
        print("[Smoke] Closing application...", flush=True)
        demo.close()
        print("[Smoke] Application closed.", flush=True)

print(
    "AGENTFORGE_SMOKE_RESULT:"
    + json.dumps({"passed": True}),
    flush=True,
)
"""


def run_in_docker(
    project_dir: Path,
    script: str,
    script_args: list[str],
    timeout: int,
) -> subprocess.CompletedProcess:

    container_name = (
        f"agentforge-validation-{uuid.uuid4().hex[:12]}"
    )

    command = [
        "docker", "run",
        "--rm",
        "--name", container_name,

        "--volume", f"{project_dir}:/workspace:ro",
        "--workdir", "/workspace",

        "--env", "UV_PROJECT_ENVIRONMENT=/tmp/agentforge-venv",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "UV_LINK_MODE=copy",
        "--env", "GRADIO_ANALYTICS_ENABLED=False",
        "--env", "GRADIO_TEMP_DIR=/tmp/gradio",

        "--memory", "1g",
        "--cpus", "1",
        "--pids-limit", "128",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",

        DOCKER_IMAGE,

        "uv", "run", "--locked",
        "python", "-c", script,

        *script_args,
    ]

    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    finally:
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )

        except (OSError, subprocess.TimeoutExpired):
            pass


def parse_result(
    stdout: str,
    marker: str,
) -> dict:

    summary_line = next(
        (
            line[len(marker):]
            for line in reversed(stdout.splitlines())
            if line.startswith(marker)
        ),
        None,
    )

    if summary_line is None:
        raise ValueError(
            "Execution did not produce a structured result."
        )

    result = json.loads(summary_line)

    if not isinstance(result, dict):
        raise ValueError(
            "Structured result must be a JSON object."
        )

    return result


def run_test_suite(
    project_dir: Path,
    filename: str,
    name: str,
) -> TestSuiteResult:

    validation = TestSuiteResult(name=name)

    if not (project_dir / filename).is_file():
        validation.reason = (
            f"Required test suite is missing: {filename}"
        )
        return validation

    try:
        result = run_in_docker(
            project_dir=project_dir,
            script=TEST_RUNNER,
            script_args=[filename],
            timeout=TEST_TIMEOUT,
        )

    except subprocess.TimeoutExpired:
        validation.reason = (
            f"{name} timed out after {TEST_TIMEOUT} seconds."
        )
        return validation

    except OSError as exc:
        validation.reason = (
            f"Unable to execute {name}: {exc}"
        )
        return validation

    validation.exit_code = result.returncode
    validation.stdout = result.stdout
    validation.stderr = result.stderr

    try:
        summary = parse_result(
            result.stdout,
            "AGENTFORGE_TEST_RESULT:",
        )

        required_fields = (
            "tests_run",
            "failures",
            "errors",
            "skipped",
            "expected_failures",
            "unexpected_successes",
        )

        for field in required_fields:
            value = summary[field]

            if type(value) is not int or value < 0:
                raise ValueError(
                    f"Invalid test result: {field}"
                )

        validation.tests_run = summary["tests_run"]
        validation.failures = summary["failures"]
        validation.errors = summary["errors"]
        validation.skipped = summary["skipped"]

        expected_failures = summary["expected_failures"]
        unexpected_successes = summary["unexpected_successes"]

    except (ValueError, KeyError, TypeError) as exc:
        validation.reason = (
            f"Unable to parse {name} results: {exc}"
        )
        return validation

    # Strict criteria for this individual suite.

    if validation.tests_run == 0:
        validation.reason = (
            f"{name}: zero tests were executed."
        )

    elif validation.failures > 0:
        validation.reason = (
            f"{name}: {validation.failures} test(s) failed."
        )

    elif validation.errors > 0:
        validation.reason = (
            f"{name}: {validation.errors} test(s) errored."
        )

    elif validation.skipped > 0:
        validation.reason = (
            f"{name}: {validation.skipped} test(s) skipped."
        )

    elif expected_failures > 0 or unexpected_successes > 0:
        validation.reason = (
            f"{name}: expected failures or "
            "unexpected successes detected."
        )

    elif result.returncode != 0:
        validation.reason = (
            f"{name}: process exited with "
            f"code {result.returncode}."
        )

    else:
        validation.passed = True
        validation.reason = (
            f"{name}: all {validation.tests_run} tests passed."
        )

    return validation


def run_smoke_test(
    project_dir: Path,
) -> SmokeTestResult:

    validation = SmokeTestResult()

    try:
        result = run_in_docker(
            project_dir=project_dir,
            script=SMOKE_RUNNER,
            script_args=[],
            timeout=SMOKE_TIMEOUT,
        )

    except subprocess.TimeoutExpired as exc:
        def decode_output(value):
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace")
            return value or ""

        validation.stdout = decode_output(exc.stdout)
        validation.stderr = decode_output(exc.stderr)

        validation.reason = (
            f"Application startup validation timed out "
            f"after {SMOKE_TIMEOUT} seconds."
        )

        return validation

    except OSError as exc:
        validation.reason = (
            f"Unable to execute startup test: {exc}"
        )
        return validation

    validation.stdout = result.stdout
    validation.stderr = result.stderr
    validation.exit_code = result.returncode

    try:
        summary = parse_result(
            result.stdout,
            "AGENTFORGE_SMOKE_RESULT:",
        )

        validation.passed = (
            summary.get("passed") is True
            and result.returncode == 0
        )

    except (ValueError, KeyError, TypeError):
        validation.passed = False

    validation.reason = (
        "Gradio application started successfully."
        if validation.passed
        else "Gradio application startup failed."
    )

    return validation


def validate_project(
    project_dir: str | Path,
) -> ValidationResult:

    project_dir = Path(project_dir).resolve()
    validation = ValidationResult()

    if not project_dir.is_dir():
        validation.reason = (
            "Generated project directory does not exist."
        )
        return validation

    try:
        check_docker_available()

    except DockerUnavailableError as exc:
        validation.reason = str(exc)
        return validation

    required_files = (
        "app.py",
        "test_backend.py",
        "test_integration.py",
    )

    missing_files = [
        filename
        for filename in required_files
        if not (project_dir / filename).is_file()
    ]

    if missing_files:
        validation.reason = (
            "Missing required files: "
            + ", ".join(missing_files)
        )
        return validation

    # Stage 1: Backend unit tests.

    validation.backend = run_test_suite(
        project_dir,
        "test_backend.py",
        "Backend unit tests",
    )

    # Stage 2: Independent application startup.

    validation.smoke = run_smoke_test(project_dir)

    # Stage 3: Frontend integration tests.
    # Only execute them if the app can start.

    if validation.smoke.passed:
        validation.integration = run_test_suite(
            project_dir,
            "test_integration.py",
            "Frontend integration tests",
        )

    # Aggregate results.

    suites = [
        suite
        for suite in (
            validation.backend,
            validation.integration,
        )
        if suite is not None
    ]

    validation.tests_run = sum(
        suite.tests_run for suite in suites
    )

    validation.failures = sum(
        suite.failures for suite in suites
    )

    validation.errors = sum(
        suite.errors for suite in suites
    )

    validation.skipped = sum(
        suite.skipped for suite in suites
    )

    stdout_sections = []
    stderr_sections = []

    if validation.backend:
        stdout_sections.append(
            "[Backend Unit Tests]\n"
            + validation.backend.stdout
        )
        stderr_sections.append(
            "[Backend Unit Tests]\n"
            + validation.backend.stderr
        )

    if validation.smoke:
        stdout_sections.append(
            "[Application Startup]\n"
            + validation.smoke.stdout
        )
        stderr_sections.append(
            "[Application Startup]\n"
            + validation.smoke.stderr
        )

    if validation.integration:
        stdout_sections.append(
            "[Frontend Integration Tests]\n"
            + validation.integration.stdout
        )
        stderr_sections.append(
            "[Frontend Integration Tests]\n"
            + validation.integration.stderr
        )

    validation.stdout = "\n\n".join(stdout_sections)
    validation.stderr = "\n\n".join(stderr_sections)

    # Final mandatory validation gate.

    validation.passed = (
        validation.backend is not None
        and validation.backend.passed
        and validation.smoke is not None
        and validation.smoke.passed
        and validation.integration is not None
        and validation.integration.passed
    )

    validation.exit_code = (
        0 if validation.passed else 1
    )

    if validation.passed:
        validation.reason = (
            f"All {validation.tests_run} tests passed "
            "and application startup succeeded."
        )

    else:
        reasons = []

        if not validation.backend.passed:
            reasons.append(validation.backend.reason)

        if not validation.smoke.passed:
            reasons.append(validation.smoke.reason)

        if validation.integration is None:
            reasons.append(
                "Frontend integration tests were not executed."
            )

        elif not validation.integration.passed:
            reasons.append(
                validation.integration.reason
            )

        validation.reason = " | ".join(reasons)

    return validation