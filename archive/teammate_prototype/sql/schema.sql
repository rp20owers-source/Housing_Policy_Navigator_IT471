CREATE TABLE IF NOT EXISTS dim_jurisdiction (
    jurisdiction_code TEXT PRIMARY KEY,
    jurisdiction_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_topic (
    topic_code TEXT PRIMARY KEY,
    topic_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    calendar_date TEXT NOT NULL UNIQUE,
    calendar_year INTEGER NOT NULL,
    calendar_month INTEGER NOT NULL CHECK (calendar_month BETWEEN 1 AND 12)
);

-- Grain: one capture of the same normalized evidence text for one source section.
CREATE TABLE IF NOT EXISTS dim_policy_version (
    policy_version_key INTEGER PRIMARY KEY,
    source_section_id TEXT NOT NULL,
    source_note TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64),
    UNIQUE (source_section_id, content_sha256),
    UNIQUE (source_section_id, policy_version_key)
);

-- Grain: one active version and review observation per section and snapshot date.
CREATE TABLE IF NOT EXISTS fact_policy_snapshot (
    snapshot_date_key INTEGER NOT NULL REFERENCES dim_date,
    source_section_id TEXT NOT NULL,
    policy_version_key INTEGER NOT NULL,
    jurisdiction_code TEXT NOT NULL REFERENCES dim_jurisdiction,
    topic_code TEXT NOT NULL REFERENCES dim_topic,
    title TEXT NOT NULL,
    publisher TEXT NOT NULL,
    source_url TEXT NOT NULL,
    section_locator TEXT NOT NULL,
    keywords_json TEXT NOT NULL,
    explanation TEXT NOT NULL,
    checked_on TEXT NOT NULL,
    effective_from TEXT,
    review_status TEXT NOT NULL CHECK (review_status IN (
        'source_checked', 'human_reviewed', 'pending', 'needs_update'
    )),
    reviewer TEXT,
    PRIMARY KEY (snapshot_date_key, source_section_id),
    FOREIGN KEY (source_section_id, policy_version_key)
        REFERENCES dim_policy_version (source_section_id, policy_version_key),
    CHECK (review_status <> 'human_reviewed' OR length(trim(coalesce(reviewer, ''))) > 0)
);

-- Grain: one fictional test fixture or opt-in classroom demo interaction.
-- No question text or personal details are retained.
CREATE TABLE IF NOT EXISTS fact_question_event (
    event_id TEXT PRIMARY KEY,
    date_key INTEGER NOT NULL REFERENCES dim_date,
    topic_code TEXT NOT NULL REFERENCES dim_topic,
    jurisdiction_code TEXT NOT NULL REFERENCES dim_jurisdiction,
    event_set TEXT NOT NULL CHECK (event_set IN ('synthetic', 'demo')),
    outcome TEXT NOT NULL CHECK (outcome IN ('answered', 'abstained', 'error')),
    correctness_pass INTEGER CHECK (correctness_pass IN (0, 1)),
    citation_support_pass INTEGER CHECK (citation_support_pass IN (0, 1)),
    CHECK (outcome = 'answered' OR citation_support_pass IS NULL)
);

CREATE INDEX IF NOT EXISTS question_event_report
    ON fact_question_event (event_set, date_key, topic_code);

INSERT OR IGNORE INTO dim_jurisdiction VALUES
    ('MA', 'Massachusetts statewide'), ('BOSTON', 'Boston only');
INSERT OR IGNORE INTO dim_topic VALUES
    ('deposits', 'Security deposits'),
    ('repairs', 'Repairs and habitability'),
    ('assistance', 'Emergency rental assistance navigation');
