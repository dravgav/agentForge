from crewai.tools import tool
from pathlib import Path
import shutil
import subprocess
import uuid
import json


SANDBOX_DIR = Path(__file__).parents[3] / "sandbox"
SANDBOX_DIR.mkdir(parents=True, exist_ok=True)


def _safe_sandbox_path(filename: str) -> Path:
    """Allow files directly inside sandbox, not absolute paths or traversal."""
    if not filename or filename in (".", "..") or filename != Path(filename).name:
        raise ValueError("Use a filename directly inside sandbox/, not a path")
    path = SANDBOX_DIR / filename
    if path.is_symlink() or not path.resolve().is_relative_to(SANDBOX_DIR.resolve()):
        raise ValueError("Filename must resolve inside sandbox/")
    return path


def reset_sandbox() -> None:
    """
    Wipe the sandbox and initialize a fresh uv project
    with Gradio and the Gradio Python client.
    """

    if SANDBOX_DIR.exists():
        shutil.rmtree(SANDBOX_DIR)

    SANDBOX_DIR.mkdir(parents=True)

    subprocess.run(
        [
            "uv",
            "init",
            "--bare",
            "--python", "3.13",
            "--no-workspace",
        ],
        cwd=SANDBOX_DIR,
        check=True,
    )

    subprocess.run(
        [
            "uv",
            "add",
            "gradio>=6,<7",
            "gradio-client",
        ],
        cwd=SANDBOX_DIR,
        check=True,
    )

@tool("List Sandbox Files")
def list_sandbox_files() -> str:
    """
    List the filenames currently in the sandbox directory.

    Returns:
        A newline-separated list of filenames, or a message if the
        sandbox is empty.
    """
    names = sorted(p.name for p in SANDBOX_DIR.iterdir())
    return "\n".join(names) if names else "The sandbox is empty."


@tool("Read Sandbox File")
def read_sandbox_file(filename: str) -> str:
    """
    Read and return the text contents of a file in the sandbox directory.

    Args:
        filename: The name of the file to read (e.g. "solution.py").
    Returns:
        The file's contents, or a message if the file does not exist.
    """
    path = _safe_sandbox_path(filename)
    if not path.is_file():
        return f"No such file in the sandbox: {filename}"
    return path.read_text()


@tool("Write Sandbox File")
def write_sandbox_file(filename: str, content: str) -> str:
    """
    Write text to a file in the sandbox directory, replacing any existing
    file with the same name.

    Args:
        filename: The name of the file to write (e.g. "solution.py").
        content: The text content to write.
    Returns:
        A confirmation message.
    """
    path = _safe_sandbox_path(filename)
    if filename in {"pyproject.toml", "uv.lock"} or filename.startswith("."):
        raise ValueError("Agents may not replace environment metadata")
    path.write_text(content)
    return f"Wrote {len(content)} characters to {filename}."


@tool("Run Sandbox Python File")
def run_sandbox_python(filename: str) -> str:
    """
    Execute a Python file from the sandbox directory inside an ephemeral
    Docker container, with the sandbox mounted as the working directory,
    using a uv run to run the code in the uv project,
    and return whatever the script printed to stdout.

    Args:
        filename: The name of the Python file to run (e.g. "solution.py").
    Returns:
        The text printed to stdout by the executed script.
    """
    if not filename.endswith(".py"):
        raise ValueError("Only .py scripts can be executed")
    _safe_sandbox_path(filename)
    try:
        result = subprocess.run(
        [
            "docker", "run", "--rm",
            "-v", f"{SANDBOX_DIR}:/workspace",
            "-v", "/workspace/.venv",
            "-w", "/workspace",
            "ghcr.io/astral-sh/uv:python3.13-bookworm-slim",
            "uv", "run", filename,
        ],
        capture_output=True,
        text=True,
        timeout=300,
        )
    except FileNotFoundError:
        return "Docker executable not found. Install and start Docker Desktop."
    except subprocess.TimeoutExpired:
        return "Docker execution timed out after 300 seconds."
    message = (
        f"Exit code: {result.returncode}\n"
        f"Standard output: {result.stdout}\n"
        f"Standard error: {result.stderr}"
    )
    return message

@tool("Run Sandbox Test Suite")
def run_sandbox_tests(filename: str) -> str:
    """
    Execute a unittest test file inside Docker.

    Use this tool to execute test_backend.py or
    test_integration.py.

    Returns actual test output and process exit code.

    Args:
        filename: Exact test filename inside the sandbox.
    """

    allowed_files = {
        "test_backend.py",
        "test_integration.py",
    }

    if filename not in allowed_files:
        return (
            "Invalid test suite. Use test_backend.py "
            "or test_integration.py."
        )

    path = _safe_sandbox_path(filename)

    if not path.is_file():
        return f"Test suite does not exist: {filename}"

    container_name = (
        f"agentforge-test-{uuid.uuid4().hex[:12]}"
    )

    command = [
        "docker", "run",
        "--rm",
        "--name", container_name,

        "--memory", "1g",
        "--cpus", "1",
        "--pids-limit", "128",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",

        "-v", f"{SANDBOX_DIR.resolve()}:/workspace:ro",
        "-w", "/workspace",

        "-e", "UV_PROJECT_ENVIRONMENT=/tmp/test-venv",
        "-e", "UV_LINK_MODE=copy",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "GRADIO_ANALYTICS_ENABLED=False",
        "-e", "GRADIO_TEMP_DIR=/tmp/gradio",

        "ghcr.io/astral-sh/uv:python3.13-bookworm-slim",

        "uv", "run", "--locked",
        "python", "-m", "unittest",
        "discover",
        "-s", ".",
        "-p", filename,
        "-v",
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )

        return (
            f"Test suite: {filename}\n"
            f"Exit code: {result.returncode}\n"
            f"Standard output:\n{result.stdout}\n"
            f"Standard error:\n{result.stderr}"
        )

    except FileNotFoundError:
        return "Docker executable not found."

    except subprocess.TimeoutExpired:
        return "Test execution timed out after 300 seconds."

    except OSError as exc:
        return f"Unable to execute test suite: {exc}"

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

GRADIO_API_INSPECTOR = """
import json
import sys
from pprint import pprint

from gradio_client import Client
from app import create_demo

calls = json.loads(sys.argv[1])

demo = create_demo()
client = None

try:
    demo.queue()

    demo.launch(
        server_name="127.0.0.1",
        share=False,
        prevent_thread_lock=True,
        show_error=True,
    )

    client = Client(demo.local_url)

    print("\\n=== GRADIO API CONTRACT ===", flush=True)
    client.view_api()

    for index, call in enumerate(calls, start=1):
        api_name = call["api_name"]
        args = call.get("args", [])

        print(
            f"\\n=== ENDPOINT CALL {index}: {api_name} ===",
            flush=True,
        )

        print("Arguments:")
        pprint(args)

        result = client.predict(
            *args,
            api_name=api_name,
        )

        print("Response type:", type(result).__name__)

        print("Actual response:")
        pprint(result)

        if isinstance(result, tuple):
            print("Individual output types:")

            for output_index, value in enumerate(result):
                print(
                    f"Output {output_index}: "
                    f"{type(value).__name__}"
                )

finally:
    try:
        if client is not None:
            close_client = getattr(client, "close", None)

            if callable(close_client):
                close_client()
    finally:
        demo.close()
"""


@tool("Inspect Gradio API")
def inspect_gradio_api(calls_json: str = "[]") -> str:
    """
    Inspect the real public API of the generated Gradio application.

    Starts a fresh application instance inside Docker and reports
    its actual named endpoints, public input parameters, output
    contracts and optional endpoint execution results.

    Use this tool before writing frontend integration tests.

    Args:
        calls_json: JSON array of endpoint calls to execute.
            Each entry must contain api_name and args.

            Example:
            [
                {
                    "api_name": "/add_item",
                    "args": ["Buy groceries"]
                }
            ]

            Use [] to inspect endpoint contracts without invoking
            any application actions.

    All calls in one invocation use the same Gradio client session.
    Separate tool invocations start with fresh application state.
    """

    if not (SANDBOX_DIR / "app.py").is_file():
        return "Cannot inspect API: app.py does not exist."

    try:
        calls = json.loads(calls_json)

        if not isinstance(calls, list):
            return "calls_json must be a JSON array."

        for call in calls:
            if not isinstance(call, dict):
                return "Each call must be a JSON object."

            api_name = call.get("api_name")
            args = call.get("args", [])

            if (
                not isinstance(api_name, str)
                or not api_name.startswith("/")
            ):
                return (
                    "Each call must specify a named API "
                    "endpoint beginning with '/'."
                )

            if not isinstance(args, list):
                return "Endpoint args must be a JSON array."

    except (json.JSONDecodeError, TypeError) as exc:
        return f"Invalid calls_json: {exc}"

    container_name = (
        f"agentforge-inspect-{uuid.uuid4().hex[:12]}"
    )

    command = [
        "docker", "run",
        "--rm",
        "--name", container_name,

        "--memory", "1g",
        "--cpus", "1",
        "--pids-limit", "128",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",

        "-v", f"{SANDBOX_DIR.resolve()}:/workspace:ro",
        "-w", "/workspace",

        "-e", "UV_PROJECT_ENVIRONMENT=/tmp/test-venv",
        "-e", "UV_LINK_MODE=copy",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "GRADIO_ANALYTICS_ENABLED=False",
        "-e", "GRADIO_TEMP_DIR=/tmp/gradio",

        "ghcr.io/astral-sh/uv:python3.13-bookworm-slim",

        "uv", "run", "--locked",
        "python", "-c",
        GRADIO_API_INSPECTOR,
        calls_json,
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )

        return (
            f"API inspection exit code: "
            f"{result.returncode}\n"
            f"Standard output:\n{result.stdout}\n"
            f"Standard error:\n{result.stderr}"
        )

    except subprocess.TimeoutExpired:
        return "Gradio API inspection timed out."

    except OSError as exc:
        return f"Unable to inspect Gradio API: {exc}"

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

sandbox_tools = [
    list_sandbox_files,
    read_sandbox_file,
    write_sandbox_file,
    run_sandbox_python,
    run_sandbox_tests,
    inspect_gradio_api,
]

def _never_cache(*_args, **_kwargs) -> bool:
    return False


# Sandbox state changes between calls (files appear/change/run), so caching tool
# results would feed agents stale data. Opt out of CrewAI's default tool caching.
for _t in sandbox_tools:
    _t.cache_function = _never_cache
