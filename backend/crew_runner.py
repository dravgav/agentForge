import os
import subprocess

from pathlib import Path
from backend.validator import (
    check_docker_available,
    DockerUnavailableError,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SANDBOX_DIR = PROJECT_ROOT / "sandbox"


def execute_crew(
    prompt: str,
    log_path: Path,
) -> bool:
    """
    Execute the existing CrewAI CLI.

    Returns True if execution exits successfully.
    Output is written to a log file.
    """

    env = os.environ.copy()
    event_path = log_path.with_suffix(".events.jsonl")

    env["ENGINEERING_REQUIREMENTS"] = prompt
    env["PYTHONUNBUFFERED"] = "1"
    env["AGENTFORGE_EVENTS_FILE"] = str(event_path)

    with log_path.open("w", encoding="utf-8") as logfile:

        try:
            # Docker preflight check
            logfile.write(
                "[Preflight] Checking Docker availability...\n"
            )
            logfile.flush()

            check_docker_available()

            logfile.write(
                "[Preflight] Docker is available.\n"
            )
            logfile.flush()

            # CrewAI execution
            logfile.write("Starting CrewAI execution...\n")
            logfile.flush()

            result = subprocess.run(
                ["uv", "run", "--env-file", ".env", "engineering_team"],
                cwd=PROJECT_ROOT,
                env=env,
                stdout=logfile,
                stderr=subprocess.STDOUT,
                timeout=1800,
                check=False,
            )

            logfile.write(
                f"\nProcess exited with code {result.returncode}\n"
            )
            logfile.flush()

            return result.returncode == 0

        # Handle Docker preflight failures
        except DockerUnavailableError as exc:
            logfile.write(
                f"\n[Preflight] Failed: {exc}\n"
            )
            logfile.flush()
            raise

        except subprocess.TimeoutExpired:
            logfile.write(
                "\nExecution timed out after 30 minutes.\n"
            )
            return False

        except Exception as exc:
            logfile.write(
                f"\nExecution failed: {type(exc).__name__}: {exc}\n"
            )
            return False