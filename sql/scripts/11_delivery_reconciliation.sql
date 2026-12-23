-- Store stream arrivals, their provenance and batch reconciliation results.
BEGIN;

CREATE TABLE IF NOT EXISTS realtime.delivery_arrival_observations (
    event_id text NOT NULL,
    facility_id text NOT NULL,
    scheduled_at timestamptz NOT NULL,
    arrived_at timestamptz NOT NULL,
    loaded_at timestamptz NOT NULL,
    observed_at timestamptz NOT NULL,
    topic text,
    kafka_partition integer,
    kafka_offset bigint,
    kafka_at timestamptz,
    spark_at timestamptz,
    PRIMARY KEY (event_id, facility_id, scheduled_at, arrived_at, loaded_at)
);

CREATE TABLE IF NOT EXISTS realtime.delivery_arrivals (
    event_id text PRIMARY KEY,
    facility_id text NOT NULL,
    scheduled_at timestamptz NOT NULL,
    scheduled_date date GENERATED ALWAYS AS ((scheduled_at AT TIME ZONE 'UTC')::date) STORED,
    arrived_at timestamptz NOT NULL,
    loaded_at timestamptz NOT NULL
);

CREATE OR REPLACE VIEW realtime.v_delivery_arrival_conflicts AS
SELECT event_id, count(DISTINCT (facility_id, scheduled_at, arrived_at)) AS variants
FROM realtime.delivery_arrival_observations
GROUP BY event_id
HAVING count(DISTINCT (facility_id, scheduled_at, arrived_at)) > 1;

CREATE TABLE IF NOT EXISTS audit.stream_delivery_evidence (
    evidence_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id text NOT NULL,
    stage text NOT NULL CHECK (stage IN ('KAFKA_ACK', 'PRODUCER_REJECTED', 'SPARK_REJECTED')),
    observed_at timestamptz NOT NULL,
    topic text,
    kafka_partition integer,
    kafka_offset bigint,
    reason text
);

CREATE INDEX IF NOT EXISTS ix_stream_delivery_evidence_lookup
    ON audit.stream_delivery_evidence (event_id, observed_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS ux_stream_delivery_evidence_offset
    ON audit.stream_delivery_evidence (stage, topic, kafka_partition, kafka_offset);

CREATE TABLE IF NOT EXISTS audit.stream_delivery_checks (
    batch_id bigint PRIMARY KEY REFERENCES control.batch (batch_id),
    snapshot_at timestamptz NOT NULL,
    cutoff_at timestamptz NOT NULL CHECK (cutoff_at <= snapshot_at),
    deferred_ids bigint NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit.stream_delivery_results (
    result_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id bigint NOT NULL REFERENCES audit.stream_delivery_checks (batch_id),
    event_id text,
    facility_id text,
    scheduled_date date,
    stream_facility_id text,
    stream_scheduled_date date,
    in_gold boolean NOT NULL,
    in_stream boolean NOT NULL,
    status text NOT NULL CHECK (
        status IN ('MATCH', 'COUNT_DIFF', 'MISSING_IN_GOLD', 'MISSING_IN_STREAM', 'NOT_COMPARABLE')
    ),
    cause text NOT NULL,
    evidence jsonb NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS ix_stream_delivery_results_batch
    ON audit.stream_delivery_results (batch_id, status);

CREATE OR REPLACE VIEW audit.v_stream_delivery_groups AS
WITH memberships AS (
    SELECT r.batch_id, r.event_id, r.status, m.facility_id, m.scheduled_date, m.side
    FROM audit.stream_delivery_results r
    CROSS JOIN LATERAL (
        VALUES (r.facility_id, r.scheduled_date, 'gold', r.in_gold),
            (r.stream_facility_id, r.stream_scheduled_date, 'stream', r.in_stream)
    ) AS m(facility_id, scheduled_date, side, present)
    WHERE m.present
)
SELECT
    batch_id,
    facility_id,
    scheduled_date,
    count(*) FILTER (WHERE side = 'gold') AS gold_count,
    count(*) FILTER (WHERE side = 'stream') AS stream_count,
    CASE
        WHEN bool_or(status = 'NOT_COMPARABLE') THEN 'NOT_COMPARABLE'
        WHEN NOT bool_or(side = 'gold') THEN 'MISSING_IN_GOLD'
        WHEN NOT bool_or(side = 'stream') THEN 'MISSING_IN_STREAM'
        WHEN array_agg(event_id ORDER BY event_id) FILTER (WHERE side = 'gold')
            = array_agg(event_id ORDER BY event_id) FILTER (WHERE side = 'stream') THEN 'MATCH'
        ELSE 'COUNT_DIFF'
    END AS status
FROM memberships
GROUP BY batch_id, facility_id, scheduled_date, status = 'NOT_COMPARABLE';

CREATE OR REPLACE VIEW audit.v_stream_delivery_summary AS
WITH counts AS (
    SELECT batch_id, status, count(*) AS delivery_ids
    FROM audit.stream_delivery_results
    GROUP BY batch_id, status
)
SELECT
    c.batch_id, b.pipeline_id, b.airflow_dag_id, c.snapshot_at, c.cutoff_at,
    c.deferred_ids, labels.status, coalesce(n.delivery_ids, 0) AS delivery_ids
FROM audit.stream_delivery_checks c
JOIN control.batch b USING (batch_id)
CROSS JOIN (
    VALUES ('MATCH'), ('COUNT_DIFF'), ('MISSING_IN_GOLD'),
        ('MISSING_IN_STREAM'), ('NOT_COMPARABLE')
) AS labels(status)
LEFT JOIN counts n ON n.batch_id = c.batch_id AND n.status = labels.status;

CREATE OR REPLACE VIEW audit.v_stream_delivery_latest AS
SELECT s.*
FROM audit.v_stream_delivery_summary s
JOIN (
    SELECT DISTINCT ON (b.pipeline_id) c.batch_id
    FROM audit.stream_delivery_checks c
    JOIN control.batch b USING (batch_id)
    ORDER BY b.pipeline_id, c.snapshot_at DESC, c.batch_id DESC
) latest USING (batch_id);

GRANT SELECT ON audit.v_stream_delivery_latest TO dashboard_ro;

COMMIT;
