-- Q3. Which answered topics had the highest assessed citation-support failures?
WITH summary AS (
    SELECT t.topic_name,
           SUM(CASE WHEN f.outcome = 'answered' THEN 1 ELSE 0 END) AS answered,
           SUM(CASE WHEN f.outcome = 'answered' AND f.citation_support_pass IS NOT NULL
                    THEN 1 ELSE 0 END) AS reviewed_answers,
           SUM(CASE WHEN f.outcome = 'answered' AND f.citation_support_pass IS NULL
                    THEN 1 ELSE 0 END) AS unreviewed_answers,
           SUM(CASE WHEN f.outcome = 'answered' AND f.citation_support_pass = 0
                    THEN 1 ELSE 0 END) AS unsupported_answers
    FROM fact_question_event f
    JOIN dim_topic t USING (topic_code)
    WHERE f.date_key >= :start_date_key AND f.event_set = :event_set
    GROUP BY t.topic_code, t.topic_name
)
SELECT topic_name, answered, reviewed_answers, unreviewed_answers, unsupported_answers,
       ROUND(100.0 * unsupported_answers / NULLIF(reviewed_answers, 0), 1)
           AS unsupported_answer_pct
FROM summary
ORDER BY unsupported_answer_pct DESC, topic_name;
