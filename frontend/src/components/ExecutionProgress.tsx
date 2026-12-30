import type {
  Agent,
  RunStatus,
  ValidationResult,
} from "../types/execution";

import AgentStatusCard from "./AgentStatusCard";

interface Props {
  agents: Agent[];
  runStatus: RunStatus;
  validation: ValidationResult | null;
}

export default function ExecutionProgress({
  agents,
  runStatus,
  validation,
}: Props) {
  const completedAgents = agents.filter(
    (agent) => agent.status === "completed"
  ).length;

  const validationCompleted =
    validation?.passed === true ? 1 : 0;

  const totalStages = agents.length + 1;

  const completedStages =
    completedAgents + validationCompleted;

  const progress = Math.round(
    (completedStages / totalStages) * 100
  );

  const validationStatus = validation
    ? validation.passed
      ? "completed"
      : "failed"
    : runStatus === "validating"
      ? "validating"
      : "pending";

  const validationLabel = validation
    ? validation.passed
      ? "Passed"
      : "Failed"
    : runStatus === "validating"
      ? "Running"
      : runStatus === "failed" || runStatus === "completed"
        ? "Not verified"
        : "Pending";

  return (
    <section className="card">
      <div className="section-heading">
        <h2>Execution Progress</h2>
        <strong>{progress}%</strong>
      </div>

      <div
        className="progress-track"
        role="progressbar"
        aria-label="Execution progress"
        aria-valuenow={progress}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="progress-fill"
          style={{ width: `${progress}%` }}
        />
      </div>

      <p className="muted">
        {completedStages} of {totalStages} stages completed
      </p>

      <div className="agent-list">
        {agents.map((agent) => (
          <AgentStatusCard
            key={agent.id}
            agent={agent}
          />
        ))}

        <div className="agent-card">
          <div>
            <h3>Automated Validation</h3>
            <p>Independent test execution in Docker</p>
          </div>

          <span
            className={`status status-${validationStatus}`}
          >
            {validationLabel}
          </span>
        </div>
      </div>
    </section>
  );
}