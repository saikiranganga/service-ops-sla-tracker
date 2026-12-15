CREATE TABLE IF NOT EXISTS dim_date (
    date_id     INT PRIMARY KEY,
    full_date   DATE UNIQUE NOT NULL,
    year        INT NOT NULL,
    month       INT NOT NULL,
    month_name  VARCHAR(15) NOT NULL,
    day_of_week VARCHAR(15) NOT NULL,
    is_weekend  BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_agency (
    agency_id   SERIAL PRIMARY KEY,
    agency_code VARCHAR(30) UNIQUE NOT NULL,
    agency_name VARCHAR(200) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_complaint_type (
    complaint_id   SERIAL PRIMARY KEY,
    complaint_type VARCHAR(120) UNIQUE NOT NULL,
    sla_target_hrs INT NOT NULL DEFAULT 48
);

CREATE TABLE IF NOT EXISTS fact_service_tickets (
    unique_key       BIGINT PRIMARY KEY,
    created_date_id  INT NOT NULL REFERENCES dim_date(date_id),
    created_ts       TIMESTAMP NOT NULL,
    closed_ts        TIMESTAMP,
    agency_id        INT NOT NULL REFERENCES dim_agency(agency_id),
    complaint_id     INT NOT NULL REFERENCES dim_complaint_type(complaint_id),
    borough          VARCHAR(40) NOT NULL,
    status           VARCHAR(40) NOT NULL,
    resolution_hours NUMERIC(10, 2),
    is_sla_breached  BOOLEAN,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tickets_created_date ON fact_service_tickets (created_date_id);
CREATE INDEX IF NOT EXISTS idx_tickets_agency_status ON fact_service_tickets (agency_id, status);