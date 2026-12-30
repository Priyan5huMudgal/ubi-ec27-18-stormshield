import { useEffect, useState } from "react";
import "./App.css";

function App() {
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadSummary() {
      try {
        const response = await fetch(
          "http://127.0.0.1:8000/api/portfolio/summary",
          { signal: controller.signal }
        );

        if (!response.ok) {
          throw new Error(`Request failed: ${response.status}`);
        }

        const data = await response.json();
        setSummary(data);
      } catch (error) {
        if (error.name !== "AbortError") {
          setSummaryError("Portfolio summary could not be loaded.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setSummaryLoading(false);
        }
      }
    }

    loadSummary();
    return () => controller.abort();
  }, []);

  const formattedTotal = summary
    ? new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 0,
      }).format(summary.total_insured_usd)
    : "—";

  return (
    <div className="stormshield-app">
      <header className="app-header">
        <a className="brand" href="#dashboard" aria-label="StormShield home">
          <span className="brand-mark" aria-hidden="true">
            S
          </span>
          <span className="brand-copy">
            <span className="brand-title">StormShield</span>
            <span className="brand-subtitle">
              Property Catastrophe Exposure Advisor
            </span>
          </span>
        </a>
        <div className="header-status" aria-label="Workspace status">
          <span className="status-dot" aria-hidden="true" />
          <span>Workspace ready</span>
        </div>
      </header>

      <div className="app-body">
        <nav className="primary-nav" aria-label="Primary navigation">
          <a
            className="nav-link is-active"
            href="#dashboard"
            aria-current="page"
          >
            <span className="nav-indicator" aria-hidden="true" />
            Dashboard
          </a>
          <a className="nav-link" href="#hazard-explorer">
            Hazard Explorer
          </a>
          <a className="nav-link" href="#renewal-reviews">
            Renewal Reviews
          </a>
          <a className="nav-link" href="#approval-queue">
            Approval Queue
          </a>
        </nav>

        <main className="dashboard" id="dashboard" aria-labelledby="page-title">
          <div className="page-heading">
            <div>
              <p className="eyebrow">Portfolio overview</p>
              <h1 id="page-title">Dashboard</h1>
            </div>
            <p className="updated-label">
              Exposure intelligence <span>&middot;</span> Ready for review
            </p>
          </div>

          <section
            className="overview-grid"
            aria-label="Portfolio overview metrics"
          >
            <article
              className="overview-panel exposure-panel"
              aria-labelledby="exposure-title"
            >
              <div className="panel-heading">
                <div>
                  <p className="eyebrow">Portfolio</p>
                  <h2 id="exposure-title">Portfolio exposure</h2>
                </div>
                <span
                  className="panel-symbol exposure-symbol"
                  aria-hidden="true"
                >
                  $
                </span>
              </div>

              <div className="empty-state" aria-live="polite">
                <span className="empty-rule" aria-hidden="true" />
                {summaryLoading ? (
                  <p>Loading portfolio data...</p>
                ) : summaryError ? (
                  <p>{summaryError}</p>
                ) : (
                  <>
                    <p>{summary.property_count.toLocaleString()} properties</p>
                    <span className="empty-detail">
                      Portfolio loaded from PostgreSQL
                    </span>
                  </>
                )}
              </div>

              <div className="panel-footnote">
                Total insured value <span>{formattedTotal}</span>
              </div>
            </article>

            <article
              className="overview-panel risk-panel"
              aria-labelledby="counties-title"
            >
              <div className="panel-heading">
                <div>
                  <p className="eyebrow">Risk watch</p>
                  <h2 id="counties-title">High-risk counties</h2>
                </div>
                <span className="panel-symbol risk-symbol" aria-hidden="true">
                  !
                </span>
              </div>
              <div className="empty-state">
                <span className="empty-rule" aria-hidden="true" />
                <p>County risk signals will appear here</p>
                <span className="empty-detail">
                  No high-risk locations to show
                </span>
              </div>
              <div className="panel-footnote">
                Counties flagged <span>&mdash;</span>
              </div>
            </article>
          </section>

          <section
            className="activity-section"
            aria-labelledby="activity-title"
          >
            <div className="activity-heading">
              <div>
                <p className="eyebrow">What needs attention</p>
                <h2 id="activity-title">Recent renewal activity</h2>
              </div>
              <a className="text-link" href="#renewal-reviews">
                View all reviews <span aria-hidden="true">&rarr;</span>
              </a>
            </div>
            <div className="activity-empty">
              <span className="activity-icon" aria-hidden="true">
                &#8599;
              </span>
              <div>
                <h3>No renewal activity yet</h3>
                <p>New and upcoming renewal reviews will show here.</p>
              </div>
              <span className="activity-count" aria-label="0 recent renewals">
                00
              </span>
            </div>
          </section>

          <footer className="dashboard-footer">
            <span>
              STORMSHIELD <span className="footer-separator">/</span> EXPOSURE
              ADVISORY
            </span>
            <span>Portfolio intelligence at a glance</span>
          </footer>
        </main>
      </div>
    </div>
  );
}

export default App;