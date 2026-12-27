<h1><img src="assets/kafka_logo.png" alt="Kafka logo" width="40" height="40" style="vertical-align: middle; margin-right: 10px;"> Kafka Speed Layer</h1>

This directory holds the opt-in Kafka replay producer, Spark Structured Streaming
job, strict stream contract and local Compose stack for `realtime.*`. It is a speed
layer only: bronze, silver, gold and Databricks marts never depend on it.

## Run locally

```bash
make stream-build
make stream-up
make stream-produce
make stream-status
```

`make stream-build` builds the local `fleet-stream:local` image. `make stream-up`
starts the `streaming` Compose profile, creates topics from
`kafka/config/topics.yml` and enables the row in `control.stream`. Host clients use
`localhost:9094`; containers use `kafka:9092`. Broker segment data lives on the
`kafka_data` volume at `/var/lib/kafka/data` (`KAFKA_LOG_DIRS`); both the broker
and the stream job use `restart: unless-stopped` so a host restart brings the
stack back without manual intervention. Host launchers load `.env` when
`python-dotenv` is available; containers take PG and Kafka settings from Compose
`env_file`. The job consumes only that prefixed topic and writes only `realtime.*`
plus append-only `audit.stream_health` rows.

`make stream-demo` replays the fixture samples into `fleet_dev` with no source
credentials. It needs the external Compose network named by `WAREHOUSE_NETWORK`
and a Postgres host reachable from the stream container (`STREAM_PG_HOST`).

## Contract and safety

- `contracts/streams/delivery_events.v1.yml` is the only accepted value shape.
- Invalid values go to the prefixed DLQ with a reason and original payload; job-side
  rejects also include topic, partition and offset.
- Valid events land once per `(event_id, event_type)` in `realtime.delivery_events_raw`.
- Events older than the committed watermark minus allowed lateness are counted in
  `late_dropped` and excluded from windows and alerts.
- Topics, DLQ payloads and logs never contain PII.
- `ENV=dev`/`ci` requires a `fleet_dev`/`fleet_it_*` database and a `dev.`/`ci.`
  topic prefix. Production streaming requires `STREAM_ALLOW_PROD=YES` and
  `CONFIRM=yes`.

## Monitoring and reconciliation

```bash
make stream-monitor
make stream-reconcile BATCH_ID=42
```

The watchdog probe records Kafka high-minus-low backlog and newest-event age in
`audit.stream_health`; the message is labelled `topic-high-low` because Spark
tracks consumed offsets in its checkpoint rather than a consumer group. Breaches
of `KAFKA_LAG_THRESHOLD` or `STREAM_FRESHNESS_THRESHOLD_MINUTES` produce a
`BREACH` message and a redacted Airflow alert.

Reconciliation compares distinct arrived deliveries by ID, facility, and
scheduled UTC date. The stream job populates `realtime.delivery_arrivals` from
retained raw rows on startup and keeps it current as new events arrive.
Conflicting arrivals retain their observed versions. The latest source
`loaded_at` wins, with facility and event timestamps breaking ties.

Apply `sql/scripts/11_delivery_reconciliation.sql` before restarting the stream
job. Reconciliation requires that job to seed retained arrivals first. Older Gold
values that were materialized from non-UTC offsets may need a separately
approved dbt backfill to acquire the corrected UTC date. The DAG records one
snapshot and cutoff in `audit.stream_delivery_checks`
and records ID-level statuses, causes, and available evidence in
`audit.stream_delivery_results`. The existing minimum-age setting determines
the cutoff. Recent events and recently acknowledged arrivals still awaiting
the sink are counted as deferred. Event-time windows remain available for
live monitoring. A disabled stream records a `STREAM_SKIPPED` warning.

## Reset

```bash
make stream-reset CONFIRM=yes
```

This drops the checkpoint and truncates only:

- `realtime.delivery_events_raw`
- `realtime.facility_service_window`
- `realtime.detention_alert`

Kafka topic retention, bronze, silver, gold, snapshots, marts and audit history are
not touched. Replay from the source or from the topic's seven-day retention after a
reset.

## Tests

```bash
make stream-test
make stream-test-integration
```

Unit tests require no broker. The Spark tests use Java 21, matching the stream
image. Set `JAVA_HOME` to the Java installation directory or put `java` on `PATH`.
Integration tests use the local Kafka profile and a
throwaway `fleet_it_*` database; they are skipped unless
`RUN_STREAM_INTEGRATION=1` and the stack is already running.

On Windows without Java, `make stream-test` uses the Java-enabled Docker test image. Both paths run the same unit suite without starting Kafka.
