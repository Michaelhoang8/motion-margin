-- Read-only queries against the local studies.sqlite file.
-- Views derive from the immutable, transactionally published report.

SELECT study_id, COUNT(*) AS analyzed_signals, SUM(rows) AS analyzed_rows
FROM signal_quality
GROUP BY study_id;

SELECT title, signal, rows, distinct_clocks, repeated_clocks, clock_regressions
FROM signal_quality
WHERE signal IN ('original:CAN/VehicleSpeed', 'revised:CAN/VehicleSpeed')
ORDER BY study_id, signal;

SELECT study_id, SUM(identical_values) AS identical_can_values,
       SUM(changed_values) AS changed_can_values
FROM release_comparison
WHERE signal LIKE 'CAN/%'
GROUP BY study_id;

SELECT study, channel, revision, status, note, report_sha256
FROM reviews
ORDER BY study, channel, revision;
