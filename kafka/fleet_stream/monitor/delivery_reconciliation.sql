-- Compare arrived delivery IDs at one recorded UTC cutoff.
WITH parameters AS (
    SELECT
        %(batch_id)s::bigint AS batch_id,
        statement_timestamp() AS snapshot_at,
        statement_timestamp() - make_interval(hours => %(age_hours)s) AS cutoff_at
    WHERE NOT EXISTS (
        SELECT 1 FROM audit.stream_delivery_checks WHERE batch_id = %(batch_id)s
    )
),
gold AS (
    SELECT
        nullif(btrim(f.event_id), '') AS event_id,
        nullif(nullif(btrim(d.facility_id), ''), '-1') AS facility_id,
        f.scheduled_datetime::date AS scheduled_date,
        f.scheduled_datetime AT TIME ZONE 'UTC' AS scheduled_at,
        f.actual_datetime AT TIME ZONE 'UTC' AS arrived_at,
        TRUE AS present
    FROM {gold_schema}.fct_delivery_events f
    LEFT JOIN {gold_schema}.dim_facilities d USING (facility_key)
    WHERE f.event_type = 'DELIVERY'
),
stream AS (
    SELECT
        nullif(btrim(a.event_id), '') AS event_id,
        nullif(btrim(a.facility_id), '') AS facility_id,
        a.scheduled_date, a.scheduled_at, a.arrived_at, TRUE AS present,
        o.observed_at, o.topic, o.kafka_partition, o.kafka_offset
    FROM realtime.delivery_arrivals a
    JOIN realtime.delivery_arrival_observations o USING (
        event_id, facility_id, scheduled_at, arrived_at, loaded_at
    )
),
paired AS (
    SELECT
        coalesce(g.event_id, s.event_id) AS event_id,
        g.facility_id, g.scheduled_date,
        s.facility_id AS stream_facility_id, s.scheduled_date AS stream_scheduled_date,
        coalesce(g.present, FALSE) AS in_gold,
        coalesce(s.present, FALSE) AS in_stream,
        (g.present IS TRUE AND (g.event_id IS NULL OR g.facility_id IS NULL
            OR g.scheduled_at IS NULL OR g.arrived_at IS NULL))
        OR (s.present IS TRUE AND (s.event_id IS NULL OR s.facility_id IS NULL
            OR s.scheduled_at IS NULL OR s.arrived_at IS NULL)) AS invalid,
        greatest(g.scheduled_at, g.arrived_at, s.scheduled_at, s.arrived_at) AS eligibility_at,
        s.observed_at, s.topic, s.kafka_partition, s.kafka_offset
    FROM gold g
    FULL OUTER JOIN stream s USING (event_id)
),
classified AS (
    SELECT
        p.*,
        CASE
            WHEN p.invalid THEN 'NOT_COMPARABLE'
            WHEN NOT p.in_gold THEN 'MISSING_IN_GOLD'
            WHEN NOT p.in_stream THEN 'MISSING_IN_STREAM'
            WHEN (p.facility_id, p.scheduled_date)
                IS DISTINCT FROM (p.stream_facility_id, p.stream_scheduled_date) THEN 'COUNT_DIFF'
            ELSE 'MATCH'
        END AS status,
        CASE
            WHEN p.invalid THEN 'INVALID_COMPARISON_KEY_OR_TIME'
            WHEN NOT p.in_stream THEN coalesce(e.stage, 'UNKNOWN')
            WHEN NOT p.in_gold THEN 'UNKNOWN'
            WHEN (p.facility_id, p.scheduled_date)
                IS DISTINCT FROM (p.stream_facility_id, p.stream_scheduled_date) THEN 'FACILITY_OR_DATE_DIFF'
            WHEN conflicts.variants IS NOT NULL THEN 'STREAM_VERSION_CONFLICT'
            ELSE 'NONE'
        END AS cause,
        jsonb_strip_nulls(jsonb_build_object(
            'stream_observed_at', p.observed_at,
            'stream_topic', p.topic,
            'stream_partition', p.kafka_partition,
            'stream_offset', p.kafka_offset,
            'stream_variants', conflicts.variants,
            'last_stage', e.stage,
            'last_stage_at', e.observed_at,
            'last_stage_topic', e.topic,
            'last_stage_partition', e.kafka_partition,
            'last_stage_offset', e.kafka_offset,
            'last_stage_reason', e.reason
        )) AS evidence,
        NOT p.invalid AND (
            coalesce(p.eligibility_at > t.cutoff_at, FALSE)
            OR coalesce(NOT p.in_stream AND e.stage = 'KAFKA_ACK'
                AND e.observed_at > t.cutoff_at, FALSE)
        ) AS deferred
    FROM paired p
    CROSS JOIN parameters t
    LEFT JOIN realtime.v_delivery_arrival_conflicts conflicts USING (event_id)
    LEFT JOIN LATERAL (
        SELECT stage, observed_at, topic, kafka_partition, kafka_offset, reason
        FROM audit.stream_delivery_evidence
        WHERE event_id = p.event_id
            AND p.in_gold AND NOT p.in_stream
            AND observed_at <= t.snapshot_at
        ORDER BY observed_at DESC, evidence_id DESC
        LIMIT 1
    ) e ON TRUE
),
recorded AS (
    INSERT INTO audit.stream_delivery_checks (batch_id, snapshot_at, cutoff_at, deferred_ids)
    SELECT batch_id, snapshot_at, cutoff_at, (SELECT count(*) FROM classified WHERE deferred)
    FROM parameters
    ON CONFLICT (batch_id) DO NOTHING
    RETURNING batch_id
)
INSERT INTO audit.stream_delivery_results (
    batch_id, event_id, facility_id, scheduled_date, stream_facility_id,
    stream_scheduled_date, in_gold, in_stream, status, cause, evidence
)
SELECT
    r.batch_id, c.event_id, c.facility_id, c.scheduled_date, c.stream_facility_id,
    c.stream_scheduled_date, c.in_gold, c.in_stream, c.status, c.cause, c.evidence
FROM classified c
CROSS JOIN recorded r
WHERE NOT c.deferred
