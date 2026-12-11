"""SQLite ETL, read-only source retrieval, and the three BI reports."""

import argparse
import csv
from contextlib import closing
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SQL = ROOT / "sql"
DEFAULT_DB = DATA / "housing.sqlite3"
DEFAULT_POLICIES = DATA / "policies.json"
DEFAULT_EVENTS = DATA / "synthetic_events.csv"
TOPICS = ("deposits", "repairs", "assistance")
JURISDICTIONS = ("MA", "BOSTON")
OUTCOMES = ("answered", "abstained", "error")
REVIEW_STATUSES = ("source_checked", "human_reviewed", "pending", "needs_update")
EVENT_FIELDS = (
    "event_id", "event_date", "topic", "jurisdiction", "outcome",
    "correctness_pass", "citation_support_pass",
)


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must contain text")
    return " ".join(value.split())


def _choice(value, choices, label):
    if value not in choices:
        raise ValueError(f"{label} must be one of {', '.join(choices)}")
    return value


def _date(value, label):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a real date in YYYY-MM-DD format") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{label} must be written as YYYY-MM-DD")
    return parsed


def _date_key(day):
    return day.year * 10000 + day.month * 100 + day.day


def _add_date(connection, day):
    key = _date_key(day)
    connection.execute(
        "INSERT OR IGNORE INTO dim_date VALUES (?, ?, ?, ?)",
        (key, day.isoformat(), day.year, day.month),
    )
    return key


def _normalize_source(raw):
    if not isinstance(raw, dict):
        raise ValueError("expected a source record object")
    required = ("id", "title", "publisher", "url", "locator", "source_note", "explanation")
    source = {field: _text(raw.get(field), field) for field in required}
    if any(character.isspace() for character in source["id"]):
        raise ValueError("id must be a single identifier without spaces")
    address = urlsplit(source["url"])
    if (address.scheme != "https" or not address.hostname or address.username
            or address.password or any(character.isspace() for character in source["url"])):
        raise ValueError("url must be a public HTTPS link")
    jurisdiction = _text(raw.get("jurisdiction"), "jurisdiction").upper()
    source["jurisdiction"] = _choice(jurisdiction, JURISDICTIONS, "jurisdiction")
    topic = _text(raw.get("topic"), "topic").lower()
    source["topic"] = _choice(topic, TOPICS, "topic")
    keywords = raw.get("keywords")
    if not isinstance(keywords, list) or not keywords:
        raise ValueError("keywords must be a non-empty list")
    source["keywords"] = list(dict.fromkeys(_text(word, "keyword").casefold() for word in keywords))
    source["checked_on"] = _date(raw.get("checked_on"), "checked_on").isoformat()
    effective = raw.get("effective_from")
    source["effective_from"] = None if effective is None else _date(effective, "effective_from").isoformat()
    source["review_status"] = _choice(raw.get("review_status", "source_checked"), REVIEW_STATUSES, "review_status")
    reviewer = raw.get("reviewer")
    source["reviewer"] = None if reviewer is None else _text(reviewer, "reviewer")
    if source["review_status"] == "human_reviewed" and not source["reviewer"]:
        raise ValueError("human_reviewed requires a reviewer")
    source["content_sha256"] = hashlib.sha256(source["source_note"].encode("utf-8")).hexdigest()
    return source


def _read_sources(path):
    raw_rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ValueError(f"{path} must contain a non-empty JSON array of source sections")
    records = {}
    for row_number, raw in enumerate(raw_rows, start=1):
        try:
            source = _normalize_source(raw)
            section = source["id"]
            if section in records and records[section] != source:
                raise ValueError(f"conflicting records for section {section}")
            records[section] = source
        except ValueError as exc:
            raise ValueError(f"{path}, record {row_number}: {exc}") from exc
    return list(records.values()), len(raw_rows)


def _score(value, label):
    if value == "":
        return None
    return int(_choice(value, ("0", "1"), label))


def _read_events(path):
    records = {}
    input_rows = 0
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or sorted(reader.fieldnames) != sorted(EVENT_FIELDS):
            raise ValueError(f"{path} must provide these CSV columns: {', '.join(EVENT_FIELDS)}")
        for raw in reader:
            input_rows += 1
            try:
                if None in raw or None in raw.values():
                    raise ValueError("row does not match the CSV header")
                values = {key: value.strip() for key, value in raw.items()}
                event_id = _text(values["event_id"], "event_id")
                if not event_id.startswith("SYN-"):
                    raise ValueError("synthetic event IDs must begin with SYN-")
                day = _date(values["event_date"], "event_date")
                topic = _choice(values["topic"].lower(), TOPICS, "topic")
                jurisdiction = _choice(values["jurisdiction"].upper(), JURISDICTIONS, "jurisdiction")
                outcome = _choice(values["outcome"].lower(), OUTCOMES, "outcome")
                correctness = _score(values["correctness_pass"], "correctness_pass")
                support = _score(values["citation_support_pass"], "citation_support_pass")
                if outcome != "answered" and support is not None:
                    raise ValueError("only answered events can have a citation-support score")
                event = (day, topic, jurisdiction, outcome, correctness, support)
                if event_id in records and records[event_id] != event:
                    raise ValueError(f"conflicting records for event {event_id}")
                records[event_id] = event
            except ValueError as exc:
                raise ValueError(f"{path}, line {reader.line_num}: {exc}") from exc
    return records, input_rows


def _load_policies(connection, snapshot_key, sources):
    connection.execute("DELETE FROM fact_policy_snapshot WHERE snapshot_date_key = ?", (snapshot_key,))
    for source in sources:
        connection.execute(
            """INSERT INTO dim_policy_version (source_section_id, source_note, content_sha256)
               VALUES (:id, :source_note, :content_sha256)
               ON CONFLICT (source_section_id, content_sha256) DO NOTHING""",
            source,
        )
        connection.execute(
            """INSERT INTO fact_policy_snapshot (
                   snapshot_date_key, source_section_id, policy_version_key, jurisdiction_code,
                   topic_code, title, publisher, source_url, section_locator, keywords_json,
                   explanation, checked_on, effective_from, review_status, reviewer
               )
               SELECT :snapshot_key, :id, policy_version_key, :jurisdiction,
                      :topic, :title, :publisher, :url, :locator, :keywords_json,
                      :explanation, :checked_on, :effective_from, :review_status, :reviewer
               FROM dim_policy_version
               WHERE source_section_id = :id AND content_sha256 = :content_sha256""",
            {**source, "snapshot_key": snapshot_key, "keywords_json": json.dumps(source["keywords"])},
        )


def build(path=DEFAULT_DB, *, policies_path=DEFAULT_POLICIES, events_path=DEFAULT_EVENTS, snapshot_date=None):
    """Load validated files in one transaction. Rebuilding a snapshot is idempotent."""
    sources, policy_input_rows = _read_sources(policies_path)
    events, event_input_rows = _read_events(events_path)
    latest_check = max(source["checked_on"] for source in sources)
    snapshot = _date(latest_check if snapshot_date is None else snapshot_date, "snapshot_date")
    if snapshot.isoformat() < latest_check:
        raise ValueError("snapshot_date cannot be earlier than a source check date")

    database = Path(path).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=15)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript("BEGIN IMMEDIATE;\n" + (SQL / "schema.sql").read_text(encoding="utf-8"))
        snapshot_key = _add_date(connection, snapshot)
        _load_policies(connection, snapshot_key, sources)
        connection.execute("DELETE FROM fact_question_event WHERE event_set = 'synthetic'")
        for event_id, (day, topic, jurisdiction, outcome, correctness, support) in events.items():
            connection.execute(
                """INSERT INTO fact_question_event VALUES (?, ?, ?, ?, 'synthetic', ?, ?, ?)""",
                (event_id, _add_date(connection, day), topic, jurisdiction, outcome, correctness, support),
            )
        versions = connection.execute("SELECT COUNT(*) FROM dim_policy_version").fetchone()[0]

    return {
        "snapshot_date": snapshot.isoformat(),
        "policy_input_rows": policy_input_rows,
        "policy_rows": len(sources),
        "duplicate_policy_rows": policy_input_rows - len(sources),
        "event_input_rows": event_input_rows,
        "synthetic_events": len(events),
        "duplicate_event_rows": event_input_rows - len(events),
        "policy_versions": versions,
        "human_reviewed_sections": sum(source["review_status"] == "human_reviewed" for source in sources),
    }


def connect_readonly(path=DEFAULT_DB):
    """Return a read-only SQLite connection. The caller owns its lifetime."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def source_records(path=DEFAULT_DB, scope="MA", *, topic=None):
    """Return source-checked records from the latest snapshot within the given scope."""
    _choice(scope, JURISDICTIONS, "scope")
    if topic is not None:
        _choice(topic, TOPICS, "topic")
    with closing(connect_readonly(path)) as connection:
        rows = connection.execute(
            """SELECT p.source_section_id AS id, p.title, p.publisher, p.source_url AS url,
                      p.jurisdiction_code AS jurisdiction, p.topic_code AS topic,
                      p.section_locator AS locator, p.keywords_json, v.source_note,
                      p.explanation, p.checked_on, p.effective_from, p.review_status,
                      v.content_sha256
               FROM fact_policy_snapshot p
               JOIN dim_policy_version v USING (policy_version_key)
               JOIN dim_date d ON d.date_key = p.snapshot_date_key
               WHERE p.snapshot_date_key = (SELECT MAX(snapshot_date_key) FROM fact_policy_snapshot)
                 AND p.review_status IN ('source_checked', 'human_reviewed')
                 AND (p.effective_from IS NULL OR p.effective_from <= d.calendar_date)
                 AND (p.jurisdiction_code = 'MA' OR p.jurisdiction_code = :scope)
                 AND (:topic IS NULL OR p.topic_code = :topic)
               ORDER BY p.source_section_id""",
            {"scope": scope, "topic": topic},
        ).fetchall()
    records = [dict(row) for row in rows]
    for record in records:
        record["keywords"] = json.loads(record.pop("keywords_json"))
    return records


def record_event(path=DEFAULT_DB, *, topic, jurisdiction, outcome, observed_on=None):
    """Store opt-in classroom demo metadata with no question text or quality score."""
    _choice(topic, TOPICS, "topic")
    _choice(jurisdiction, JURISDICTIONS, "jurisdiction")
    _choice(outcome, OUTCOMES, "outcome")
    day = _date(observed_on, "observed_on") if observed_on is not None else date.today()
    event_id = f"DEMO-{uuid4().hex}"
    uri = Path(path).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=15)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        date_key = _add_date(connection, day)
        connection.execute(
            "INSERT INTO fact_question_event VALUES (?, ?, ?, ?, 'demo', ?, NULL, NULL)",
            (event_id, date_key, topic, jurisdiction, outcome),
        )
    return event_id


def reports(path=DEFAULT_DB, *, snapshot_date=None, start_date=None, event_set="synthetic"):
    """Run the fixed report catalog with bound date and event-set filters."""
    _choice(event_set, ("synthetic", "demo"), "event_set")
    with closing(connect_readonly(path)) as connection:
        connection.execute("BEGIN")
        if snapshot_date is None:
            snapshot_date = connection.execute(
                """SELECT MAX(d.calendar_date) FROM fact_policy_snapshot p
                   JOIN dim_date d ON d.date_key = p.snapshot_date_key"""
            ).fetchone()[0]
            if snapshot_date is None:
                raise ValueError("warehouse has no policy snapshot; run the ETL first")
        snapshot_key = _date_key(_date(snapshot_date, "snapshot_date"))
        has_snapshot = connection.execute(
            "SELECT 1 FROM fact_policy_snapshot WHERE snapshot_date_key = ? LIMIT 1", (snapshot_key,)
        ).fetchone()
        if has_snapshot is None:
            raise ValueError(f"warehouse has no policy snapshot on {snapshot_date}")
        if start_date is None:
            start_date = connection.execute(
                """SELECT MIN(d.calendar_date) FROM fact_question_event e
                   JOIN dim_date d USING (date_key) WHERE e.event_set = ?""", (event_set,)
            ).fetchone()[0] or snapshot_date
        parameters = {
            "snapshot_date_key": snapshot_key,
            "start_date_key": _date_key(_date(start_date, "start_date")),
            "event_set": event_set,
        }
        result = {"snapshot_date": snapshot_date, "start_date": start_date, "event_set": event_set}
        for table in ("coverage", "abstentions", "source_support"):
            query = (SQL / f"{table}.sql").read_text(encoding="utf-8")
            result[table] = [dict(row) for row in connection.execute(query, parameters)]
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "reports"))
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--snapshot-date")
    parser.add_argument("--start-date")
    parser.add_argument("--event-set", choices=("synthetic", "demo"), default="synthetic")
    args = parser.parse_args()
    try:
        if args.operation == "build":
            result = build(args.db, snapshot_date=args.snapshot_date)
        else:
            result = reports(args.db, snapshot_date=args.snapshot_date, start_date=args.start_date,
                             event_set=args.event_set)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Warehouse error: {exc}\n")
    print(json.dumps(result, indent=2))
