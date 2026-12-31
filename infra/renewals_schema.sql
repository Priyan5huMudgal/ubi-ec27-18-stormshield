CREATE TABLE IF NOT EXISTS renewals (
    renewal_id text PRIMARY KEY,
    property_id text NOT NULL REFERENCES properties(property_id),
    county_fips character(5) NOT NULL REFERENCES counties(county_fips),
    renewal_date date NOT NULL,
    sum_insured_usd numeric(14, 2) NOT NULL CHECK (sum_insured_usd > 0),
    workflow_status text NOT NULL CHECK (length(trim(workflow_status)) > 0),
    data_source text NOT NULL CHECK (length(trim(data_source)) > 0)
);

CREATE INDEX IF NOT EXISTS renewals_date_status_idx
    ON renewals (renewal_date, workflow_status);

CREATE TABLE IF NOT EXISTS renewal_reviews (
    review_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    renewal_id text NOT NULL REFERENCES renewals(renewal_id),
    generated_at timestamptz NOT NULL DEFAULT now(),
    model_name text NOT NULL,
    summary text NOT NULL,
    evidence jsonb NOT NULL,
    tool_trace jsonb NOT NULL,
    review_status text NOT NULL DEFAULT 'pending_review'
        CHECK (length(trim(review_status)) > 0)
);

CREATE INDEX IF NOT EXISTS renewal_reviews_renewal_date_idx
    ON renewal_reviews (renewal_id, generated_at DESC);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    renewal_id text NOT NULL REFERENCES renewals(renewal_id),
    review_id bigint REFERENCES renewal_reviews(review_id),
    action text NOT NULL CHECK (length(trim(action)) > 0),
    actor text NOT NULL DEFAULT 'system',
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS audit_log_renewal_date_idx
    ON audit_log (renewal_id, created_at DESC);

CREATE TABLE IF NOT EXISTS users (
    user_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE
        CHECK (length(trim(username)) > 0),
    password_hash text NOT NULL
        CHECK (length(trim(password_hash)) > 0),
    role text NOT NULL
        CHECK (role IN ('underwriter', 'senior_reviewer', 'admin')),
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE renewal_reviews
    ADD COLUMN IF NOT EXISTS decision_note text,
    ADD COLUMN IF NOT EXISTS decided_by text REFERENCES users(username),
    ADD COLUMN IF NOT EXISTS decided_at timestamptz;