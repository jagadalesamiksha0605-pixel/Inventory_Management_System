import { AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";

/**
 * Full-screen startup overlay rendered strictly during initial application bootstrap.
 * Displays the Inventory Management System manufacturing warehouse visual, official Inventory Management System branding, and
 * real-stage initialization progress with graceful error recovery.
 */
export default function StartupScreen({
  progress = 0,
  message = "Initializing Inventory Management System...",
  error = null,
  plant = "PLT-01",
  fading = false,
  onRetry,
  onTransitionEnd,
}) {
  const pct = Math.max(0, Math.min(100, Math.round(progress)));
  const isComplete = !error && pct >= 100;

  return (
    <div
      className={
        "startup-screen" +
        (fading ? " is-fading" : "") +
        (error ? " is-error" : "") +
        (isComplete ? " is-complete" : "")
      }
      role="dialog"
      aria-modal="true"
      aria-label="Inventory Management System Application Startup"
      onTransitionEnd={(e) => {
        if (fading && e.target === e.currentTarget && e.propertyName === "opacity") {
          onTransitionEnd?.();
        }
      }}
    >
      <img
        src="/inventory-startup-background.svg"
        alt=""
        aria-hidden="true"
        className="startup-bg-ambient"
      />
      <img
        src="/inventory-startup-background.svg"
        alt="Inventory Management System manufacturing and warehouse environment"
        className="startup-bg"
      />
      <div className="startup-scrim" aria-hidden="true" />

      <div className="startup-content">
        <header className="startup-brand-card">
          <img
            src="/inventory-system-logo.svg"
            alt="Inventory Management System"
            className="startup-logo"
          />
          <div className="startup-brand-divider" aria-hidden="true" />
          <div className="startup-brand-text">
            <h1>Inventory Management System</h1>
            <p>Intelligent Inventory Management for Manufacturing</p>
          </div>
        </header>

        <section
          className="startup-dock"
          aria-live="polite"
          aria-busy={!error && !isComplete}
        >
          {error ? (
            <div className="startup-error">
              <div className="startup-error-info">
                <AlertCircle size={18} className="startup-error-icon" aria-hidden="true" />
                <div>
                  <strong>Unable to initialize Inventory Management System</strong>
                  <p>{error}</p>
                </div>
              </div>
              <button
                type="button"
                className="btn primary startup-retry-btn"
                onClick={onRetry}
              >
                <RefreshCw size={14} aria-hidden="true" />
                Retry Connection
              </button>
            </div>
          ) : (
            <>
              <div className="startup-status-row">
                <div className="startup-status-label">
                  {isComplete ? (
                    <CheckCircle2 size={16} className="startup-check-icon" aria-hidden="true" />
                  ) : (
                    <span className="startup-pulse-dot" aria-hidden="true" />
                  )}
                  <span key={message} className="startup-message">
                    {message}
                  </span>
                </div>
                <span className="startup-pct">{pct}%</span>
              </div>

              <div
                className="startup-track"
                role="progressbar"
                aria-valuenow={pct}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={message}
              >
                <div
                  className="startup-fill"
                  style={{ width: `${pct}%` }}
                />
              </div>

              <div className="startup-meta">
                <span>Plant: {plant || "PLT-01"}</span>
                <span>{isComplete ? "Workspace ready" : "Synchronizing live plant data"}</span>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
