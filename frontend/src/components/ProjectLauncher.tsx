import type {
  RunStatus,
  ValidationResult,
} from "../types/execution";

interface Props {
  canLaunch: boolean;
  launching: boolean;
  launchError: string | null;
  onLaunch: () => void;
  runStatus: RunStatus;
  validation: ValidationResult | null;
}

export default function ProjectLauncher({
  canLaunch,
  launching,
  launchError,
  onLaunch,
  runStatus,
  validation,
}: Props) {
  let message = "Available after successful validation.";

  if (launching) {
    message = "Starting your application...";
  } else if (canLaunch) {
    message =
      "Your project passed mandatory validation and is ready to launch.";
  } else if (runStatus === "validating") {
    message = "Waiting for backend tests and frontend validation to finish.";
  } else if (validation && !validation.passed) {
    message = "Launch blocked: mandatory validation failed.";
  } else if (runStatus === "failed") {
    message = "Launch unavailable: project execution failed.";
  } else if (runStatus === "completed") {
    message = "Launch unavailable: project is not verified or ready.";
  } else if (
    runStatus === "running" ||
    runStatus === "queued"
  ) {
    message = "Waiting for the engineering team to finish.";
  }

  return (
    <section className="card launcher">
      <div>
        <h2>Generated Application</h2>

        <p className="muted">{message}</p>

        {launchError && (
          <p role="alert" className="launch-error">
            {launchError}
          </p>
        )}
      </div>

      <button
        disabled={!canLaunch || launching}
        onClick={onLaunch}
      >
        {launching ? "Launching..." : "Launch Project"}
      </button>
    </section>
  );
}