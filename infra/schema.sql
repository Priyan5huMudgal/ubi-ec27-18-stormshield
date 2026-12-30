CREATE TABLE counties (
    county_fips CHAR(5) PRIMARY KEY
        CHECK (county_fips ~ '^[0-9]{5}$'),
    state_fips CHAR(2) NOT NULL
        CHECK (state_fips ~ '^[0-9]{2}$'),
    state_name TEXT NOT NULL,
    county_name TEXT NOT NULL
);

CREATE TABLE storm_events_agg (
    county_fips CHAR(5) NOT NULL
        REFERENCES counties (county_fips),
    year SMALLINT NOT NULL
        CHECK (year BETWEEN 2016 AND 2025),
    peril TEXT NOT NULL
        CHECK (length(trim(peril)) > 0),
    event_count INTEGER NOT NULL
        CHECK (event_count > 0),
    property_damage_usd NUMERIC(18, 2) NOT NULL DEFAULT 0
        CHECK (property_damage_usd >= 0),
    property_damage_missing_count INTEGER NOT NULL DEFAULT 0
        CHECK (property_damage_missing_count >= 0),
    crop_damage_usd NUMERIC(18, 2) NOT NULL DEFAULT 0
        CHECK (crop_damage_usd >= 0),
    crop_damage_missing_count INTEGER NOT NULL DEFAULT 0
        CHECK (crop_damage_missing_count >= 0),
    PRIMARY KEY (county_fips, year, peril)
);

CREATE TABLE hazard_scores (
    county_fips CHAR(5) NOT NULL
        REFERENCES counties (county_fips),
    peril TEXT NOT NULL
        CHECK (length(trim(peril)) > 0),
    period_start_year SMALLINT NOT NULL,
    period_end_year SMALLINT NOT NULL,
    event_count INTEGER NOT NULL
        CHECK (event_count > 0),
    hazard_score NUMERIC(5, 2) NOT NULL
        CHECK (hazard_score BETWEEN 0 AND 100),
    comparison_counties INTEGER NOT NULL
        CHECK (comparison_counties > 0),
    property_damage_usd NUMERIC(18, 2) NOT NULL DEFAULT 0
        CHECK (property_damage_usd >= 0),
    property_damage_missing_count INTEGER NOT NULL DEFAULT 0
        CHECK (property_damage_missing_count >= 0),
    crop_damage_usd NUMERIC(18, 2) NOT NULL DEFAULT 0
        CHECK (crop_damage_usd >= 0),
    crop_damage_missing_count INTEGER NOT NULL DEFAULT 0
        CHECK (crop_damage_missing_count >= 0),
    PRIMARY KEY (
        county_fips,
        peril,
        period_start_year,
        period_end_year
    ),
    CHECK (period_start_year <= period_end_year)
);

CREATE TABLE properties (
    property_id TEXT PRIMARY KEY,
    county_fips CHAR(5) NOT NULL
        REFERENCES counties (county_fips),
    sum_insured_usd NUMERIC(14, 2) NOT NULL
        CHECK (sum_insured_usd > 0),
    construction_type TEXT NOT NULL
        CHECK (length(trim(construction_type)) > 0)
);

CREATE INDEX storm_events_agg_peril_year_idx
    ON storm_events_agg (peril, year);

CREATE INDEX hazard_scores_peril_score_idx
    ON hazard_scores (peril, hazard_score DESC);

CREATE INDEX properties_county_idx
    ON properties (county_fips);