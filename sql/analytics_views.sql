-- 1. Agency SLA & P90 Turnaround Scorecard
CREATE OR REPLACE VIEW vw_agency_sla_scorecard AS
SELECT
    a.agency_code,
    a.agency_name,
    COUNT(*) AS total_tickets,
    COUNT(*) FILTER (WHERE t.closed_ts IS NOT NULL) AS closed_tickets,
    COUNT(*) FILTER (WHERE t.closed_ts IS NULL) AS open_backlog,
    ROUND((AVG(CASE WHEN NOT t.is_sla_breached THEN 1.0 ELSE 0.0 END) * 100)::NUMERIC, 1) AS sla_compliance_pct,
    ROUND(AVG(t.resolution_hours)::NUMERIC, 2) AS avg_resolution_hrs,
    ROUND(
        (PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY t.resolution_hours))::NUMERIC,
        2
    ) AS p90_resolution_hrs,
    DENSE_RANK() OVER (ORDER BY AVG(CASE WHEN NOT t.is_sla_breached THEN 1.0 ELSE 0.0 END) DESC) AS sla_rank
FROM fact_service_tickets t
JOIN dim_agency a ON t.agency_id = a.agency_id
GROUP BY a.agency_code, a.agency_name;

-- 2. Open Backlog Aging Buckets
CREATE OR REPLACE VIEW vw_open_backlog_aging AS
SELECT
    t.unique_key,
    a.agency_code,
    c.complaint_type,
    t.borough,
    t.created_ts,
    ROUND((EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - t.created_ts)) / 3600.0)::NUMERIC, 1) AS age_hours,
    CASE
        WHEN EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - t.created_ts)) / 3600.0 <= 24 THEN '0-24 Hours'
        WHEN EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - t.created_ts)) / 3600.0 <= 72 THEN '1-3 Days'
        WHEN EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - t.created_ts)) / 3600.0 <= 168 THEN '3-7 Days'
        ELSE '7+ Days (Critical)'
    END AS aging_bucket
FROM fact_service_tickets t
JOIN dim_agency a         ON t.agency_id = a.agency_id
JOIN dim_complaint_type c ON t.complaint_id = c.complaint_id
WHERE t.closed_ts IS NULL;

-- 3. Daily Ticket Volume & SLA Trend
CREATE OR REPLACE VIEW vw_daily_sla_trend AS
SELECT
    d.full_date,
    d.day_of_week,
    d.is_weekend,
    COUNT(*) AS total_tickets,
    COUNT(*) FILTER (WHERE t.is_sla_breached) AS breached_tickets,
    ROUND((AVG(CASE WHEN NOT t.is_sla_breached THEN 1.0 ELSE 0.0 END) * 100)::NUMERIC, 1) AS sla_compliance_pct,
    ROUND(AVG(t.resolution_hours)::NUMERIC, 2) AS avg_resolution_hrs
FROM fact_service_tickets t
JOIN dim_date d ON t.created_date_id = d.date_id
GROUP BY d.full_date, d.day_of_week, d.is_weekend
ORDER BY d.full_date;