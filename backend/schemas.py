
from typing import Literal
from pydantic import BaseModel, Field

RunStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "validating",
]

class TestSuiteResponse(BaseModel):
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


class SmokeTestResponse(BaseModel):
    passed: bool = False
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    reason: str = ""

class ValidationResponse(BaseModel):
    passed: bool = False

    tests_run: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0

    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    reason: str = ""

    backend: TestSuiteResponse | None = None
    integration: TestSuiteResponse | None = None
    smoke: SmokeTestResponse | None = None

class CreateRunRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=20000)

class RunResponse(BaseModel):
    run_id: str
    status: RunStatus
    logs: list[str] = Field(default_factory=list)
    artifact_ready: bool = False
    error: str | None = None
    agent_statuses: dict[str, str] = Field(default_factory=dict)
    validation: ValidationResponse | None = None

class LaunchResponse(BaseModel):
    run_id: str
    status: Literal["running"]
    url: str