import type {
    RunStatus,
    ValidationResult,
    TestSuiteResult,
  } from "../types/execution";
  
  interface Props {
    runStatus: RunStatus;
    validation: ValidationResult | null;
  }
  
  interface SuiteProps {
    title: string;
    result: TestSuiteResult | null;
  }
  
  function TestSuiteCard({
    title,
    result,
  }: SuiteProps) {
    return (
      <div className="validation-suite">
        <div className="section-heading">
          <h3>{title}</h3>
  
          <span
            className={`status status-${
              result
                ? result.passed
                  ? "completed"
                  : "failed"
                : "pending"
            }`}
          >
            {result
              ? result.passed
                ? "Passed"
                : "Failed"
              : "Not run"}
          </span>
        </div>
  
        {result && (
          <>
            <div className="validation-grid">
              <div className="validation-metric">
                <span>Tests Run</span>
                <strong>{result.tests_run}</strong>
              </div>
  
              <div className="validation-metric">
                <span>Failures</span>
                <strong>{result.failures}</strong>
              </div>
  
              <div className="validation-metric">
                <span>Errors</span>
                <strong>{result.errors}</strong>
              </div>
  
              <div className="validation-metric">
                <span>Skipped</span>
                <strong>{result.skipped}</strong>
              </div>
            </div>
  
            <p
              className={
                result.passed
                  ? "validation-success"
                  : "validation-failed"
              }
            >
              {result.reason}
            </p>
          </>
        )}
      </div>
    );
  }
  
  export default function ValidationStatus({
    runStatus,
    validation,
  }: Props) {
    const status = validation
      ? validation.passed
        ? "completed"
        : "failed"
      : runStatus === "validating"
        ? "validating"
        : "pending";
  
    const statusLabel = validation
      ? validation.passed
        ? "Passed"
        : "Failed"
      : runStatus === "validating"
        ? "Validating"
        : runStatus === "failed"
          ? "Not verified"
          : "Pending";
  
    return (
      <section className="card">
        <div className="section-heading">
          <h2>Automated Validation</h2>
  
          <span className={`status status-${status}`}>
            {statusLabel}
          </span>
        </div>
  
        {runStatus === "validating" && (
          <p className="muted">
            Running backend unit tests, application startup
            checks and frontend integration tests...
          </p>
        )}
  
        {!validation &&
          runStatus !== "validating" && (
            <p className="muted">
              {runStatus === "failed"
                ? "Validation did not finish."
                : "Validation begins after project generation."}
            </p>
          )}
  
        {validation && (
          <>
            <div className="validation-suites">
              <TestSuiteCard
                title="Backend Unit Tests"
                result={validation.backend ?? null}
              />
  
              <div className="validation-suite">
                <div className="section-heading">
                  <h3>Application Startup</h3>
  
                  <span
                    className={`status status-${
                      validation.smoke
                        ? validation.smoke.passed
                          ? "completed"
                          : "failed"
                        : "pending"
                    }`}
                  >
                    {validation.smoke
                      ? validation.smoke.passed
                        ? "Passed"
                        : "Failed"
                      : "Not run"}
                  </span>
                </div>
  
                {validation.smoke && (
                  <p className="muted">
                    {validation.smoke.reason}
                  </p>
                )}
              </div>
  
              <TestSuiteCard
                title="Frontend Integration Tests"
                result={validation.integration ?? null}
              />
            </div>
  
            <div className="validation-overall">
              <strong>
                Overall Result:{" "}
                {validation.passed ? "Passed" : "Failed"}
              </strong>
  
              <p
                className={
                  validation.passed
                    ? "validation-success"
                    : "validation-failed"
                }
              >
                {validation.reason}
              </p>
            </div>
          </>
        )}
      </section>
    );
  }