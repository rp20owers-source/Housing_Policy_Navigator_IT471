-- Q1. Where does the selected corpus have source coverage and review gaps?
WITH coverage AS (
    SELECT topic_code, jurisdiction_code,
           COUNT(*) AS captured_sections,
           SUM(CASE WHEN review_status IN ('source_checked', 'human_reviewed')
                    THEN 1 ELSE 0 END) AS source_checked_sections,
           SUM(CASE WHEN review_status = 'human_reviewed'
                    THEN 1 ELSE 0 END) AS human_reviewed_sections
    FROM fact_policy_snapshot
    WHERE snapshot_date_key = :snapshot_date_key
    GROUP BY topic_code, jurisdiction_code
)
SELECT t.topic_name, j.jurisdiction_name,
       COALESCE(c.captured_sections, 0) AS captured_sections,
       COALESCE(c.source_checked_sections, 0) AS source_checked_sections,
       COALESCE(c.human_reviewed_sections, 0) AS human_reviewed_sections
FROM dim_topic t
CROSS JOIN dim_jurisdiction j
LEFT JOIN coverage c USING (topic_code, jurisdiction_code)
ORDER BY t.topic_name, j.jurisdiction_name;
