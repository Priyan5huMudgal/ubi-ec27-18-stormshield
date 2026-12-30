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