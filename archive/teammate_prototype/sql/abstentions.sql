-- Q2. Which topics have the most abstentions in the selected event dataset?
SELECT t.topic_name,
       COUNT(*) AS total_events,
       SUM(CASE WHEN f.outcome = 'abstained' THEN 1 ELSE 0 END) AS abstentions,
       SUM(CASE WHEN f.outcome = 'error' THEN 1 ELSE 0 END) AS errors,
       ROUND(100.0 * SUM(CASE WHEN f.outcome = 'abstained' THEN 1 ELSE 0 END)
             / COUNT(*), 1) AS abstention_pct
FROM fact_question_event f
JOIN dim_topic t USING (topic_code)
WHERE f.date_key >= :start_date_key AND f.event_set = :event_set
GROUP BY t.topic_code, t.topic_name
ORDER BY abstention_pct DESC, total_events DESC, t.topic_name;
