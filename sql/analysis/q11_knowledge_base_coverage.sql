-- DATA-QUALITY CHECK (assistant knowledge base): where does the verified knowledge base cover each topic, and where
-- are the gaps? Every topic x jurisdiction pair is listed, including pairs with no section. Massachusetts sections
-- apply in Boston too; Boston rows count Boston-only resources.
-- Adapted from the team's earlier prototype coverage report (archive/teammate_prototype/sql/coverage.sql) to the
-- DuckDB warehouse. Every section here passed rule R9 (excerpt found verbatim in the saved official page).
WITH jurisdictions AS (
    SELECT DISTINCT jurisdiction FROM policy_section
),
coverage AS (
    SELECT topic_key, jurisdiction,
           CAST(COUNT(*) AS INTEGER)                                        AS verified_sections,
           CAST(COUNT(DISTINCT url) AS INTEGER)                             AS official_pages,
           CAST(SUM(CASE WHEN url LIKE '%malegislature.gov%' THEN 1 ELSE 0 END) AS INTEGER) AS statute_sections,
           CAST(SUM(CASE WHEN url NOT LIKE '%malegislature.gov%' THEN 1 ELSE 0 END) AS INTEGER) AS guide_sections,
           MAX(retrieved_at)                                                AS latest_retrieval
    FROM policy_section
    GROUP BY topic_key, jurisdiction
)
SELECT t.topic_label,
       j.jurisdiction,
       COALESCE(c.verified_sections, 0) AS verified_sections,
       COALESCE(c.official_pages, 0)    AS official_pages,
       COALESCE(c.statute_sections, 0)  AS statute_sections,
       COALESCE(c.guide_sections, 0)    AS guide_sections,
       c.latest_retrieval
FROM dim_policy_topic t
CROSS JOIN jurisdictions j
LEFT JOIN coverage c ON c.topic_key = t.topic_key AND c.jurisdiction = j.jurisdiction
ORDER BY t.topic_key, j.jurisdiction DESC;
