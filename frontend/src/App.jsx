import { useEffect, useState } from "react";
import "./App.css";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const HAZARD_PAGE_SIZE = 25;

function App() {
  const [accessToken, setAccessToken] = useState(
    () => sessionStorage.getItem("stormshield_access_token") || ""
  );
  const [currentUser, setCurrentUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);

  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState("");

  const [hazards, setHazards] = useState([]);
  const [hazardsLoading, setHazardsLoading] = useState(true);
  const [hazardsError, setHazardsError] = useState("");

  const [explorerItems, setExplorerItems] = useState([]);
  const [explorerLoading, setExplorerLoading] = useState(false);
  const [explorerError, setExplorerError] = useState("");
  const [explorerQuery, setExplorerQuery] = useState("");
  const [explorerPeril, setExplorerPeril] = useState("");
  const [explorerPerils, setExplorerPerils] = useState([]);
  const [explorerPage, setExplorerPage] = useState(0);
  const [explorerTotal, setExplorerTotal] = useState(0);

  const [renewals, setRenewals] = useState([]);
  const [renewalsLoading, setRenewalsLoading] = useState(true);
  const [renewalsError, setRenewalsError] = useState("");

  const [reviewResults, setReviewResults] = useState({});
  const [reviewErrors, setReviewErrors] = useState({});
  const [reviewLoadingId, setReviewLoadingId] = useState("");

  const [decisionNotes, setDecisionNotes] = useState({});
  const [decisionErrors, setDecisionErrors] = useState({});
  const [decisionLoadingId, setDecisionLoadingId] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function verifySession() {
      if (!accessToken) {
        setCurrentUser(null);
        setAuthLoading(false);
        return;
      }

      try {
        const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
          headers: {
            Authorization: `Bearer ${accessToken}`,
          },
        });

        if (response.status === 401) {
          sessionStorage.removeItem("stormshield_access_token");
          setAccessToken("");
          setCurrentUser(null);
          setLoginError("Your login expired. Please sign in again.");
          return;
        }

        if (!response.ok) {
          throw new Error(`Could not verify login: ${response.status}`);
        }

        const user = await response.json();
        if (!cancelled) {
          setCurrentUser(user);
          setLoginError("");
        }
      } catch (error) {
        if (!cancelled) {
          setCurrentUser(null);
          setLoginError(error.message || "Could not verify your login.");
        }
      } finally {
        if (!cancelled) {
          setAuthLoading(false);
        }
      }
    }

    verifySession();

    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  async function handleLogin(event) {
    event.preventDefault();
    setLoginLoading(true);
    setLoginError("");

    try {
      const body = new URLSearchParams({
        grant_type: "password",
        username: loginUsername,
        password: loginPassword,
        scope: "",
      });

      const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || `Login failed: ${response.status}`);
      }

      sessionStorage.setItem("stormshield_access_token", data.access_token);
      setAccessToken(data.access_token);
      setCurrentUser(data.user);
      setLoginPassword("");
    } catch (error) {
      setLoginError(error.message || "Login failed.");
    } finally {
      setLoginLoading(false);
    }
  }

  function handleLogout() {
    sessionStorage.removeItem("stormshield_access_token");
    setAccessToken("");
    setCurrentUser(null);
    setReviewResults({});
  }

  useEffect(() => {
    if (!accessToken || !currentUser) {
      return;
    }

    const controller = new AbortController();
    setSummaryLoading(true);
    setSummaryError("");

    async function loadSummary() {
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/portfolio/summary`,
          {
            signal: controller.signal,
            headers: {
              Authorization: `Bearer ${accessToken}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error(`Request failed: ${response.status}`);
        }

        setSummary(await response.json());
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
  }, [accessToken, currentUser]);

  useEffect(() => {
    if (!accessToken || !currentUser) {
      return;
    }

    const controller = new AbortController();
    setHazardsLoading(true);
    setHazardsError("");

    async function loadHazards() {
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/hazards/top-counties`,
          {
            signal: controller.signal,
            headers: {
              Authorization: `Bearer ${accessToken}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error(`Request failed: ${response.status}`);
        }

        const data = await response.json();
        setHazards(data.items || []);
      } catch (error) {
        if (error.name !== "AbortError") {
          setHazardsError("County hazard scores could not be loaded.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setHazardsLoading(false);
        }
      }
    }

    loadHazards();
    return () => controller.abort();
  }, [accessToken, currentUser]);

  useEffect(() => {
    if (!accessToken || !currentUser) {
      return;
    }

    const controller = new AbortController();

    async function loadExplorerHazards() {
      setExplorerLoading(true);
      setExplorerError("");

      try {
        const params = new URLSearchParams({
          q: explorerQuery,
          limit: String(HAZARD_PAGE_SIZE),
          offset: String(explorerPage * HAZARD_PAGE_SIZE),
        });

        if (explorerPeril) {
          params.set("peril", explorerPeril);
        }

        const response = await fetch(
          `${API_BASE_URL}/api/hazards?${params.toString()}`,
          {
            signal: controller.signal,
            headers: {
              Authorization: `Bearer ${accessToken}`,
            },
          }
        );

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || `Hazard request failed: ${response.status}`
          );
        }

        setExplorerItems(data.items || []);
        setExplorerTotal(data.total || 0);
        setExplorerPerils(data.available_perils || []);
      } catch (error) {
        if (error.name !== "AbortError") {
          setExplorerError(error.message || "Could not load hazard results.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setExplorerLoading(false);
        }
      }
    }

    loadExplorerHazards();
    return () => controller.abort();
  }, [
    accessToken,
    currentUser,
    explorerQuery,
    explorerPeril,
    explorerPage,
  ]);

  useEffect(() => {
    if (!accessToken || !currentUser) {
      return;
    }

    const controller = new AbortController();
    setRenewalsLoading(true);
    setRenewalsError("");

    async function loadUpcomingRenewals() {
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/renewals/upcoming`,
          {
            signal: controller.signal,
            headers: {
              Authorization: `Bearer ${accessToken}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error(`Request failed: ${response.status}`);
        }

        const data = await response.json();
        const renewalItems = data.items || [];
        setRenewals(renewalItems);

        const savedReviewEntries = await Promise.all(
          renewalItems.map(async (renewal) => {
            try {
              const reviewResponse = await fetch(
                `${API_BASE_URL}/api/renewals/${encodeURIComponent(
                  renewal.renewal_id
                )}/reviews?limit=1`,
                {
                  signal: controller.signal,
                  headers: {
                    Authorization: `Bearer ${accessToken}`,
                  },
                }
              );

              if (!reviewResponse.ok) {
                return null;
              }

              const reviewData = await reviewResponse.json();
              const latestReview = reviewData.items?.[0];

              return latestReview
                ? [renewal.renewal_id, latestReview]
                : null;
            } catch (error) {
              if (error.name !== "AbortError") {
                return null;
              }
              return null;
            }
          })
        );

        if (!controller.signal.aborted) {
          setReviewResults(
            Object.fromEntries(savedReviewEntries.filter(Boolean))
          );
        }
      } catch (error) {
        if (error.name !== "AbortError") {
          setRenewalsError("Upcoming renewals could not be loaded.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setRenewalsLoading(false);
        }
      }
    }

    loadUpcomingRenewals();
    return () => controller.abort();
  }, [accessToken, currentUser]);

  async function generateReview(renewalId) {
    setReviewLoadingId(renewalId);
    setReviewErrors((current) => ({
      ...current,
      [renewalId]: "",
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/renewals/${encodeURIComponent(renewalId)}/review`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${accessToken}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || `Review request failed: ${response.status}`
        );
      }

      setReviewResults((current) => ({
        ...current,
        [renewalId]: data,
      }));
    } catch (error) {
      setReviewErrors((current) => ({
        ...current,
        [renewalId]:
          error.message || "Could not generate the renewal review.",
      }));
    } finally {
      setReviewLoadingId("");
    }
  }

  async function recordDecision(renewalId, review, decision) {
    const note = (decisionNotes[renewalId] || "").trim();

    if (note.length < 10) {
      setDecisionErrors((current) => ({
        ...current,
        [renewalId]: "Enter a decision note of at least 10 characters.",
      }));
      return;
    }

    const confirmed = window.confirm(
      `Record the senior decision "${decision}" for review ${review.review_id}?`
    );
    if (!confirmed) {
      return;
    }

    setDecisionLoadingId(String(review.review_id));
    setDecisionErrors((current) => ({
      ...current,
      [renewalId]: "",
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/renewals/${encodeURIComponent(
          renewalId
        )}/reviews/${review.review_id}/decision`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${accessToken}`,
          },
          body: JSON.stringify({ decision, note }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || `Decision request failed: ${response.status}`
        );
      }

      setReviewResults((current) => ({
        ...current,
        [renewalId]: {
          ...current[renewalId],
          review_status: data.review_status,
          decision_note: data.decision_note,
          decided_by: data.decided_by,
          decided_at: data.decided_at,
        },
      }));

      setRenewals((current) =>
        current.map((renewal) =>
          renewal.renewal_id === renewalId
            ? { ...renewal, workflow_status: data.review_status }
            : renewal
        )
      );

      setDecisionNotes((current) => ({
        ...current,
        [renewalId]: "",
      }));
    } catch (error) {
      setDecisionErrors((current) => ({
        ...current,
        [renewalId]:
          error.message || "Could not record the senior decision.",
      }));
    } finally {
      setDecisionLoadingId("");
    }
  }

  const formattedTotal = summary
    ? new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 0,
      }).format(summary.total_insured_usd)
    : "-";

  if (authLoading) {
    return <main style={{ padding: "32px" }}>Checking login...</main>;
  }

  if (!currentUser) {
    return (
      <main
        style={{
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          padding: "24px",
          background: "#f3f7f4",
          fontFamily: "Arial, sans-serif",
        }}
      >
        <form
          onSubmit={handleLogin}
          style={{
            width: "min(100%, 380px)",
            padding: "28px",
            background: "white",
            border: "1px solid #d6e4dc",
            borderRadius: "10px",
          }}
        >
          <h1>StormShield login</h1>
          <p>Sign in to open the synthetic demo dashboard.</p>

          <label htmlFor="login-username">Username</label>
          <input
            id="login-username"
            value={loginUsername}
            onChange={(event) => setLoginUsername(event.target.value)}
            autoComplete="username"
            required
            style={{
              display: "block",
              width: "100%",
              boxSizing: "border-box",
              margin: "8px 0 16px",
              padding: "10px",
            }}
          />

          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            type="password"
            value={loginPassword}
            onChange={(event) => setLoginPassword(event.target.value)}
            autoComplete="current-password"
            required
            style={{
              display: "block",
              width: "100%",
              boxSizing: "border-box",
              margin: "8px 0 16px",
              padding: "10px",
            }}
          />

          {loginError && (
            <p role="alert" style={{ color: "#a43628" }}>
              {loginError}
            </p>
          )}

          <button type="submit" disabled={loginLoading}>
            {loginLoading ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </main>
    );
  }

  const pendingReviewRenewals = renewals.filter(
    (renewal) =>
      reviewResults[renewal.renewal_id]?.review_status === "pending_review"
  );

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

        <div className="header-status" aria-label="Signed-in user">
          <span className="status-dot" aria-hidden="true" />
          <span>
            {currentUser.username} ({currentUser.role.replaceAll("_", " ")})
          </span>
          <button type="button" onClick={handleLogout}>
            Log out
          </button>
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
                ) : summary ? (
                  <>
                    <p>{summary.property_count.toLocaleString()} properties</p>
                    <span className="empty-detail">
                      Portfolio loaded from PostgreSQL
                    </span>
                  </>
                ) : (
                  <p>No portfolio data is available.</p>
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

              <div className="empty-state hazard-state" aria-live="polite">
                {hazardsLoading ? (
                  <p>Loading county hazard scores...</p>
                ) : hazardsError ? (
                  <p>{hazardsError}</p>
                ) : hazards.length === 0 ? (
                  <p>No hazard scores found.</p>
                ) : (
                  <div className="hazard-list">
                    {hazards.map((hazard) => (
                      <div
                        className="hazard-row"
                        key={`${hazard.county_fips}-${hazard.peril}`}
                      >
                        <div className="hazard-location">
                          <span className="hazard-county">
                            {hazard.county_name}, {hazard.state_name}
                          </span>
                          <span className="hazard-peril">{hazard.peril}</span>
                        </div>
                        <div className="hazard-score">
                          <strong>{hazard.hazard_score.toFixed(1)}</strong>
                          <small>score</small>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="panel-footnote">
                County-peril results shown <span>{hazards.length || "-"}</span>
              </div>
            </article>
          </section>

          <section
            className="activity-section"
            id="hazard-explorer"
            aria-labelledby="hazard-explorer-title"
          >
            <div className="activity-heading">
              <div>
                <p className="eyebrow">Historical NOAA data</p>
                <h2 id="hazard-explorer-title">Hazard Explorer</h2>
              </div>
            </div>

            <p>
              Hazard scores are relative comparisons between counties within
              each peril. They are not probabilities of loss or predictions of
              future damage.
            </p>

            <form
              onSubmit={(event) => {
                event.preventDefault();
                setExplorerPage(0);
              }}
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                margin: "16px 0",
              }}
            >
              <label style={{ flex: "1 1 240px" }}>
                Search county, state, or FIPS
                <input
                  type="search"
                  value={explorerQuery}
                  onChange={(event) => {
                    setExplorerQuery(event.target.value);
                    setExplorerPage(0);
                  }}
                  placeholder="For example, Florida or 12029"
                  style={{
                    display: "block",
                    width: "100%",
                    boxSizing: "border-box",
                    marginTop: "6px",
                    padding: "10px",
                  }}
                />
              </label>

              <label style={{ flex: "1 1 200px" }}>
                Peril
                <select
                  value={explorerPeril}
                  onChange={(event) => {
                    setExplorerPeril(event.target.value);
                    setExplorerPage(0);
                  }}
                  style={{
                    display: "block",
                    width: "100%",
                    boxSizing: "border-box",
                    marginTop: "6px",
                    padding: "10px",
                  }}
                >
                  <option value="">All perils</option>
                  {explorerPerils.map((peril) => (
                    <option key={peril} value={peril}>
                      {peril}
                    </option>
                  ))}
                </select>
              </label>
            </form>

            <p aria-live="polite">
              {explorerLoading
                ? "Loading hazard results..."
                : `${explorerTotal.toLocaleString()} county-peril results`}
            </p>

            {explorerError ? (
              <p role="alert">{explorerError}</p>
            ) : explorerItems.length === 0 && !explorerLoading ? (
              <p>No matching hazard results were found.</p>
            ) : (
              <div className="hazard-list" aria-live="polite">
                {explorerItems.map((hazard) => (
                  <article
                    className="hazard-row"
                    key={`${hazard.county_fips}-${hazard.peril}`}
                  >
                    <div className="hazard-location">
                      <span className="hazard-county">
                        {hazard.county_name}, {hazard.state_name}
                      </span>
                      <span className="hazard-peril">
                        {hazard.peril} · {hazard.event_count} events ·{" "}
                        {hazard.period_start_year}–{hazard.period_end_year}
                      </span>
                      <span className="hazard-peril">
                        {Number(hazard.property_count || 0).toLocaleString()} properties ·{" "}
                        {new Intl.NumberFormat("en-US", {
                          style: "currency",
                          currency: "USD",
                          maximumFractionDigits: 0,
                        }).format(Number(hazard.total_insured_usd || 0))}{" "}
                        insured value
                      </span>
                    </div>
                    <div className="hazard-score">
                      <strong>{hazard.hazard_score.toFixed(1)}</strong>
                      <small>relative score</small>
                    </div>
                  </article>
                ))}
              </div>
            )}

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "12px",
                marginTop: "16px",
              }}
            >
              <button
                type="button"
                disabled={explorerPage === 0 || explorerLoading}
                onClick={() => setExplorerPage((page) => page - 1)}
              >
                Previous
              </button>
              <span>Page {explorerPage + 1}</span>
              <button
                type="button"
                disabled={
                  explorerLoading ||
                  (explorerPage + 1) * HAZARD_PAGE_SIZE >= explorerTotal
                }
                onClick={() => setExplorerPage((page) => page + 1)}
              >
                Next
              </button>
            </div>
          </section>

          <section
            className="activity-section"
            id="renewal-reviews"
            aria-labelledby="activity-title"
          >
            <div className="activity-heading">
              <div>
                <p className="eyebrow">Renewal schedule</p>
                <h2 id="activity-title">Upcoming renewals</h2>
              </div>
              <a className="text-link" href="#renewal-reviews">
                View all reviews <span aria-hidden="true">&rarr;</span>
              </a>
            </div>

            <div className="renewal-list" aria-live="polite">
              {renewalsLoading ? (
                <p className="renewal-message">Loading upcoming renewals...</p>
              ) : renewalsError ? (
                <p className="renewal-message">{renewalsError}</p>
              ) : renewals.length === 0 ? (
                <p className="renewal-message">No upcoming renewals.</p>
              ) : (
                renewals.map((renewal) => {
                  const review = reviewResults[renewal.renewal_id];
                  const reviewError = reviewErrors[renewal.renewal_id];
                  const isLoading =
                    reviewLoadingId === renewal.renewal_id;
                  const isFinalized =
                    review && review.review_status !== "pending_review";
                  const guidelineSections =
                    review?.evidence?.guidelines?.guideline_sections || [];

                  return (
                    <article
                      className="renewal-row"
                      key={renewal.renewal_id}
                      style={{
                        alignItems: "flex-start",
                        flexWrap: "wrap",
                      }}
                    >
                      <span className="activity-icon" aria-hidden="true">
                        R
                      </span>

                      <div
                        className="renewal-details"
                        style={{ flex: "1 1 240px", minWidth: 0 }}
                      >
                        <h3>
                          {renewal.county_name}, {renewal.state_name}
                        </h3>
                        <p>
                          Due{" "}
                          {new Date(
                            `${renewal.renewal_date}T00:00:00`
                          ).toLocaleDateString("en-US", {
                            month: "short",
                            day: "numeric",
                            year: "numeric",
                          })}{" "}
                          &middot;{" "}
                          {renewal.workflow_status.replaceAll("_", " ")}
                        </p>

                        <button
                          type="button"
                          onClick={() => generateReview(renewal.renewal_id)}
                          disabled={Boolean(reviewLoadingId) || isFinalized}
                          aria-busy={isLoading}
                          style={{
                            marginTop: "10px",
                            padding: "8px 12px",
                            border: "0",
                            borderRadius: "5px",
                            backgroundColor: isLoading ? "#7d9b91" : "#126b55",
                            color: "#ffffff",
                            font: "inherit",
                            fontWeight: 600,
                            cursor: isLoading ? "wait" : "pointer",
                          }}
                        >
                          {isLoading
                            ? "Generating review..."
                            : isFinalized
                              ? "Decision recorded"
                              : review
                                ? "Regenerate AI review"
                                : "Generate AI review"}
                        </button>

                        {reviewError && (
                          <p
                            role="alert"
                            style={{
                              marginTop: "10px",
                              color: "#a43628",
                            }}
                          >
                            {reviewError}
                          </p>
                        )}

                        {review && (
                          <section
                            aria-label={`AI review for ${renewal.renewal_id}`}
                            style={{
                              marginTop: "14px",
                              padding: "14px",
                              border: "1px solid #d6e4dc",
                              borderRadius: "6px",
                              backgroundColor: "#f7faf8",
                            }}
                          >
                            <h4 style={{ margin: "0 0 8px" }}>
                              AI-assisted review summary
                            </h4>
                            <p
                              style={{
                                margin: "0",
                                lineHeight: 1.55,
                                whiteSpace: "pre-wrap",
                              }}
                            >
                              {review.summary}
                            </p>

                            <p style={{ margin: "12px 0 4px" }}>
                              <strong>Review status:</strong>{" "}
                              {review.review_status.replaceAll("_", " ")}
                            </p>

                            {review.decision_note && (
                              <p style={{ margin: "8px 0" }}>
                                <strong>Senior reviewer note:</strong>{" "}
                                {review.decision_note}
                              </p>
                            )}

                            <p style={{ margin: "12px 0 4px" }}>
                              <strong>Retrieved guideline sections</strong>
                            </p>
                            {guidelineSections.length > 0 ? (
                              <ul
                                style={{
                                  margin: "4px 0 12px",
                                  paddingLeft: "20px",
                                }}
                              >
                                {guidelineSections.map((section) => (
                                  <li
                                    key={`${section.source_document}-${section.chunk_index}`}
                                  >
                                    {section.source_document} —{" "}
                                    {section.section_title}
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p>No guideline sections were returned.</p>
                            )}

                            <p
                              style={{
                                margin: "10px 0 0",
                                fontSize: "0.9em",
                              }}
                            >
                              Synthetic demo information. A senior human
                              reviewer makes the final decision.
                            </p>

                            <details style={{ marginTop: "12px" }}>
                              <summary>Show evidence and tool trace</summary>
                              <pre
                                style={{
                                  maxHeight: "320px",
                                  overflow: "auto",
                                  whiteSpace: "pre-wrap",
                                  overflowWrap: "anywhere",
                                  fontSize: "0.8em",
                                }}
                              >
                                {JSON.stringify(
                                  {
                                    evidence: review.evidence,
                                    trace: review.trace,
                                  },
                                  null,
                                  2
                                )}
                              </pre>
                            </details>
                          </section>
                        )}
                      </div>

                      <span className="renewal-value">
                        {new Intl.NumberFormat("en-US", {
                          style: "currency",
                          currency: "USD",
                          maximumFractionDigits: 0,
                        }).format(renewal.sum_insured_usd)}
                      </span>
                    </article>
                  );
                })
              )}
            </div>
          </section>

          <section
            className="activity-section"
            id="approval-queue"
            aria-labelledby="approval-queue-title"
          >
            <div className="activity-heading">
              <div>
                <p className="eyebrow">Senior review</p>
                <h2 id="approval-queue-title">Approval queue</h2>
              </div>
            </div>

            {currentUser.role !== "senior_reviewer" ? (
              <p className="renewal-message">
                Senior reviewer access is required to record decisions.
              </p>
            ) : pendingReviewRenewals.length === 0 ? (
              <p className="renewal-message">
                No saved AI reviews are waiting for a senior decision. Generate
                a review from an upcoming renewal to add it to this queue.
              </p>
            ) : (
              <div className="renewal-list">
                {pendingReviewRenewals.map((renewal) => {
                  const review = reviewResults[renewal.renewal_id];
                  const isSaving =
                    decisionLoadingId === String(review.review_id);

                  return (
                    <article
                      className="renewal-row"
                      key={`approval-${review.review_id}`}
                      style={{ alignItems: "flex-start", flexWrap: "wrap" }}
                    >
                      <span className="activity-icon" aria-hidden="true">
                        A
                      </span>

                      <div
                        className="renewal-details"
                        style={{ flex: "1 1 300px", minWidth: 0 }}
                      >
                        <h3>
                          {renewal.county_name}, {renewal.state_name}
                        </h3>
                        <p>
                          Renewal {renewal.renewal_id} &middot; Review{" "}
                          {review.review_id} &middot; Pending senior decision
                        </p>

                        <label
                          htmlFor={`decision-note-${review.review_id}`}
                          style={{ display: "block", marginTop: "12px" }}
                        >
                          Decision note
                        </label>
                        <textarea
                          id={`decision-note-${review.review_id}`}
                          value={decisionNotes[renewal.renewal_id] || ""}
                          onChange={(event) =>
                            setDecisionNotes((current) => ({
                              ...current,
                              [renewal.renewal_id]: event.target.value,
                            }))
                          }
                          minLength={10}
                          maxLength={2000}
                          rows={3}
                          placeholder="Explain the senior review decision (at least 10 characters)."
                          style={{
                            display: "block",
                            width: "100%",
                            boxSizing: "border-box",
                            marginTop: "6px",
                            padding: "10px",
                            font: "inherit",
                            backgroundColor: "#ffffff",
                            color: "#12332a",
                            border: "1px solid #b8cbc1",
                            borderRadius: "6px",
                          }}
                        />

                        {decisionErrors[renewal.renewal_id] && (
                          <p role="alert" style={{ color: "#a43628" }}>
                            {decisionErrors[renewal.renewal_id]}
                          </p>
                        )}

                        <div
                          style={{
                            display: "flex",
                            flexWrap: "wrap",
                            gap: "8px",
                            marginTop: "10px",
                          }}
                        >
                          {["approved", "declined", "referred"].map(
                            (decision) => (
                              <button
                                key={decision}
                                type="button"
                                disabled={Boolean(decisionLoadingId)}
                                onClick={() =>
                                  recordDecision(
                                    renewal.renewal_id,
                                    review,
                                    decision
                                  )
                                }
                                style={{
                                  padding: "8px 12px",
                                  border: "1px solid #126b55",
                                  borderRadius: "5px",
                                  background: "white",
                                  color: "#126b55",
                                  font: "inherit",
                                  fontWeight: 600,
                                  cursor: isSaving ? "wait" : "pointer",
                                }}
                              >
                                {isSaving
                                  ? "Saving..."
                                  : decision[0].toUpperCase() +
                                    decision.slice(1)}
                              </button>
                            )
                          )}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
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