# Gold Layer: Trucking Logistics Star Schema

The gold layer is a **star schema of 9 tables**: 6 dimensions (the "who / what / where / when") and 3 facts (the "what happened", with numbers). Every fact row points at dimension rows through surrogate keys, so any business question becomes *"pick a fact, join the dimensions you want to slice by, aggregate"*.

| | Tables |
|---|---|
| **Dimensions (6)** | `dim_date` · `dim_customers` · `dim_drivers` · `dim_equipment` · `dim_facilities` · `dim_routes` |
| **Facts (3)** | `fct_shipments` · `fct_delivery_events` · `fct_fleet_events` |

**Contents**
1. [ERD](#1-erd)
2. [Table catalogue](#2-table-catalogue)
3. [Relationships explained](#3-relationships-explained)
4. [How the model was designed (13 tables to 9)](#4-how-the-model-was-designed)
5. [Conventions](#5-conventions)
6. [Source to target lineage](#6-source-to-target-lineage)
7. [Example queries](#7-example-queries)
8. [Verify the models (quick check)](#8-verify-the-models-quick-check)
9. [Known limitations](#9-known-limitations)
10. [Migration notes](#10-migration-notes)

---

## 1. ERD

```mermaid
erDiagram
    dim_date ||--o{ fct_shipments       : "load_date_key / dispatch_date_key"
    dim_date ||--o{ fct_delivery_events : "scheduled_date_key / actual_date_key"
    dim_date ||--o{ fct_fleet_events    : "event_date_key"

    dim_customers ||--o{ fct_shipments       : "customer_key"
    dim_customers ||--o{ fct_delivery_events : "customer_key (via load)"

    dim_routes ||--o{ fct_shipments : "route_key"

    dim_drivers ||--o{ fct_shipments       : "driver_key"
    dim_drivers ||--o{ fct_delivery_events : "driver_key (via trip)"
    dim_drivers ||--o{ fct_fleet_events    : "driver_key"

    dim_equipment ||--o{ fct_shipments       : "truck_key / trailer_key"
    dim_equipment ||--o{ fct_delivery_events : "truck_key (via trip)"
    dim_equipment ||--o{ fct_fleet_events    : "truck_key"

    dim_facilities ||--o{ fct_delivery_events : "facility_key"

    dim_date {
        int date_key PK "YYYYMMDD, -1 = Unknown"
        date date_day
        int year_number
        string quarter_name
        string year_month
        string month_name
        int iso_week_number
        string day_name
        bool is_weekend
    }
    dim_customers {
        string customer_key PK "MD5(customer_id)"
        string customer_id UK
        string customer_name
        string customer_type
        string credit_terms_band
        string account_status
        numeric annual_revenue_potential
    }
    dim_routes {
        string route_key PK "MD5(route_id)"
        string route_id UK
        string lane_name
        string haul_type
        bool is_intrastate
        int typical_distance_miles
        numeric base_rate_per_mile
    }
    dim_drivers {
        string driver_key PK "MD5(driver_id)"
        string driver_id UK
        string full_name "PII"
        string license_number_hash "salted SHA-256"
        string age_band
        string employment_status
        string cdl_class
        string experience_band
        string tenure_band
    }
    dim_equipment {
        string equipment_key PK "MD5(equipment_id)"
        string equipment_id UK "truck_id or trailer_id"
        string equipment_type "Truck / Trailer"
        string make "N/A for trailers"
        string trailer_type "N/A for trucks"
        string status
        string age_band
        string fuel_type
        string home_terminal
    }
    dim_facilities {
        string facility_key PK "MD5(facility_id)"
        string facility_id UK
        string facility_name
        string facility_type
        string city_state
        int dock_doors
    }

    fct_shipments {
        string shipment_key PK "one row per load"
        string load_id "degenerate"
        string trip_id "degenerate"
        string customer_key FK
        string route_key FK
        string driver_key FK
        string truck_key FK "role: truck"
        string trailer_key FK "role: trailer"
        int load_date_key FK
        int dispatch_date_key FK
        string load_status
        numeric revenue
        numeric total_charges
        int actual_distance_miles
        numeric fuel_gallons_used
        numeric idle_time_hours
    }
    fct_delivery_events {
        string event_key PK "one row per stop"
        string trip_id "degenerate"
        string load_id "degenerate"
        string facility_key FK
        string driver_key FK
        string truck_key FK
        string customer_key FK
        int scheduled_date_key FK
        int actual_date_key FK
        string event_type
        bool on_time_flag
        numeric delay_minutes
        numeric detention_hours
    }
    fct_fleet_events {
        string event_key PK "Fuel / Maintenance / Safety"
        string event_category
        string event_type
        string trip_id "degenerate"
        string truck_key FK
        string driver_key FK
        int event_date_key FK
        numeric event_cost
        numeric gallons
        numeric labour_hours
        numeric claim_amount
    }

    classDef dimension fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef calendar  fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef fact      fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12

    class dim_customers,dim_routes,dim_drivers,dim_equipment,dim_facilities dimension
    class dim_date calendar
    class fct_shipments,fct_delivery_events,fct_fleet_events fact
```

**Colour legend:** 🟦 blue = dimension · 🟩 green = calendar dimension (`dim_date`) · 🟧 orange = fact.
`PK` = primary key (surrogate), `UK` = unique natural key, `FK` = foreign key to a dimension. Only the most useful columns are drawn; the full column list is in `schema.yml`.

> Colours need Mermaid 10.7 or newer (GitHub and GitLab are fine). On an older renderer the diagram still works, just without colour.

**How to read it:** every line is *one dimension row to many fact rows* (`||--o{`). Dimensions never point at each other, and facts never point at each other. That is what makes it a star: each fact sits in the middle with dimensions around it.

---

## 2. Table catalogue

| Table | Type | Grain (one row = ...) | Primary key | What it answers |
|---|---|---|---|---|
| `dim_date` | Dimension | one calendar day (+ Unknown) | `date_key` (YYYYMMDD int, `-1` = Unknown) | Year / quarter / month / ISO week / weekday slicing |
| `dim_customers` | Dimension | one customer (+ Unknown) | `customer_key` | Who ships with us: type, credit terms, status |
| `dim_drivers` | Dimension | one driver (+ Unknown) | `driver_key` | Who drives: age band, experience, tenure, CDL class (PII reduced) |
| `dim_equipment` | Dimension | one truck **or** trailer (+ Unknown) | `equipment_key` | What moves the freight: type, make, age, status |
| `dim_facilities` | Dimension | one facility (+ Unknown) | `facility_key` | Where stops happen: terminals, warehouses, cross-docks, DCs |
| `dim_routes` | Dimension | one lane, origin to destination (+ Unknown) | `route_key` | Lane, haul type (short / medium / long), rate card |
| `fct_shipments` | Fact | one **load**, with trip measures summed across its trips | `shipment_key` | Revenue, charges, miles, fuel, idle time, MPG, speed |
| `fct_delivery_events` | Fact | one **pickup / delivery stop** | `event_key` | On-time performance, delay, detention |
| `fct_fleet_events` | Fact | one **fuel purchase, maintenance work order or safety incident** | `event_key` | Fuel spend, maintenance cost, downtime, incidents, claims |

---

## 3. Relationships explained

### 3.1 Fact to dimension map

| Fact | Foreign key | Points to | Role / meaning |
|---|---|---|---|
| `fct_shipments` | `customer_key` | `dim_customers` | Who booked the load |
| | `route_key` | `dim_routes` | The lane the load travels |
| | `driver_key` | `dim_drivers` | Driver on the latest trip (`-1` if the load has no trip yet) |
| | `truck_key` | `dim_equipment` | **Role: truck** |
| | `trailer_key` | `dim_equipment` | **Role: trailer** (same table, second role) |
| | `load_date_key` | `dim_date` | **Role: load date** |
| | `dispatch_date_key` | `dim_date` | **Role: dispatch date** (`-1` if not dispatched) |
| `fct_delivery_events` | `facility_key` | `dim_facilities` | Where the stop happened |
| | `driver_key` | `dim_drivers` | Inherited from the parent trip |
| | `truck_key` | `dim_equipment` | Inherited from the parent trip |
| | `customer_key` | `dim_customers` | Inherited from the parent load |
| | `scheduled_date_key` | `dim_date` | **Role: scheduled** |
| | `actual_date_key` | `dim_date` | **Role: actual** (`-1` if the stop has not happened) |
| `fct_fleet_events` | `truck_key` | `dim_equipment` | Which truck was fuelled / serviced / involved |
| | `driver_key` | `dim_drivers` | Driver (`-1` for maintenance: no driver) |
| | `event_date_key` | `dim_date` | Purchase / service / incident date |

Every relationship is **many-to-one** (many fact rows to one dimension row).

### 3.2 Four ideas worth knowing

| Idea | Meaning here |
|---|---|
| **Conformed dimension** | One dimension shared by several facts. `dim_drivers`, `dim_equipment`, `dim_date` and `dim_customers` are used by more than one fact, so "driver X" or "March 2026" means the same thing everywhere. This is what lets you compare facts. |
| **Role-playing dimension** | One dimension used several times by the same fact. `dim_date` is a load date *and* a dispatch date; `dim_equipment` is a truck *and* a trailer. Same table, different foreign-key column. |
| **Degenerate dimension** | An identifier that lives in the fact and has no dimension table: `load_id`, `trip_id`. Use it to group or trace rows; do not expect to join it to anything. |
| **Unknown member** | Every dimension has a row with natural id `'-1'` (`date_key = -1` for dates). Facts point at it when the source value is missing, so foreign keys are never NULL and inner joins never silently drop rows. |

### 3.3 Why facts do not join to each other

`fct_shipments` has one row per load even when that load has several trips, `fct_delivery_events` has several rows per load, and `fct_fleet_events` has several rows per truck. If you join two facts directly you repeat rows of the first one and **inflate its sums** (revenue counted once per stop, for example).

The safe pattern is **aggregate each fact on its own, then join the results on shared dimension keys**:

```sql
-- WRONG: revenue is repeated once per delivery event
SELECT SUM(s.revenue)
FROM fct_shipments s JOIN fct_delivery_events e ON e.load_id = s.load_id;

-- RIGHT: aggregate each fact to the same grain first, then join (see example 3 in section 7)
WITH s AS (SELECT truck_key, SUM(revenue) AS revenue FROM fct_shipments GROUP BY truck_key),
     c AS (SELECT truck_key, SUM(event_cost) AS cost FROM fct_fleet_events GROUP BY truck_key)
SELECT * FROM s JOIN c USING (truck_key);
```

---

## 4. How the model was designed

### 4.1 Step by step

The design follows the standard dimensional-modelling method: business process, then grain, then dimensions, then measures.

1. **Pick the business processes.** What does the company actually do?
   - *Sell and move freight*: a customer books a **load** on a **route**; a driver with a truck and trailer runs a **trip**.
   - *Serve stops*: pickups and deliveries at **facilities**.
   - *Run the fleet*: **fuel**, **maintenance** and **safety incidents** on trucks.
2. **Declare the grain** of each fact (what exactly is one row?). This is decided first because it fixes what can be counted and summed. See the catalogue in section 2.
3. **Choose the dimensions.** Describe each fact by *who* (customer, driver), *what* (equipment), *where* (facility, route) and *when* (date).
4. **Choose the measures.** Additive ones (revenue, miles, cost, hours) can be summed across any dimension. Non-additive ones (MPG, speed, price per gallon, idle share) must be computed as a ratio of sums, never averaged.

This first pass produced **13 tables** (7 dimensions, 6 facts). It was a correct star schema, but several tables were near-duplicates of each other.

### 4.2 Consolidation: 13 tables to 9

```mermaid
flowchart LR
    subgraph BEFORE["BEFORE: 13 tables"]
        direction TB
        o_date[dim_date]:::old
        o_cust[dim_customers]:::old
        o_drv[dim_drivers]:::old
        o_fac[dim_facilities]:::old
        o_rte[dim_routes]:::old
        o_trk[dim_trucks]:::old
        o_trl[dim_trailers]:::old
        o_load[fct_loads]:::old
        o_trip[fct_trips]:::old
        o_del[fct_delivery_events]:::old
        o_fuel[fct_fuel_purchases]:::old
        o_mnt[fct_maintenance]:::old
        o_saf[fct_safety_incidents]:::old
    end

    subgraph AFTER["AFTER: 9 tables"]
        direction TB
        n_date[dim_date]:::cal
        n_cust[dim_customers]:::dim
        n_drv[dim_drivers]:::dim
        n_fac[dim_facilities]:::dim
        n_rte[dim_routes]:::dim
        n_eq["dim_equipment<br/>(NEW)"]:::merged
        n_ship["fct_shipments<br/>(NEW)"]:::merged
        n_del[fct_delivery_events]:::fact
        n_fleet["fct_fleet_events<br/>(NEW)"]:::merged
    end

    o_date --> n_date
    o_cust --> n_cust
    o_drv  --> n_drv
    o_fac  --> n_fac
    o_rte  --> n_rte
    o_trk  -->|merged| n_eq
    o_trl  -->|merged| n_eq
    o_load -->|merged| n_ship
    o_trip -->|merged| n_ship
    o_del  --> n_del
    o_fuel -->|merged| n_fleet
    o_mnt  -->|merged| n_fleet
    o_saf  -->|merged| n_fleet

    classDef old    fill:#f3f4f6,stroke:#9ca3af,stroke-dasharray:4 3,color:#374151
    classDef dim    fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef cal    fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef fact   fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    classDef merged fill:#ede9fe,stroke:#7c3aed,stroke-width:3px,color:#4c1d95
```

**Legend:** grey dashed = old table · 🟪 purple = new merged table · blue / green / orange = unchanged.

**Rule used:** merge when tables describe the *same kind of thing* at the *same grain*. Never merge tables whose grains differ.

| New table | Replaces | Why it is safe to merge | Trade-off | Revisit when |
|---|---|---|---|---|
| **`dim_equipment`** | `dim_trucks` + `dim_trailers` | Both are fleet assets with the same core attributes (VIN, model year, acquisition date, status, age). Facts that need both now use **one** dimension twice (`truck_key`, `trailer_key`). One place to browse the fleet. | Some columns only apply to one type (`fuel_type` on a trailer). They are filled with `'N/A'`, and `equipment_type` tells you which rows to use. | Trucks and trailers grow many type-specific attributes. |
| **`fct_shipments`** | `fct_loads` + `fct_trips` | A load and its trips are the **same shipment** seen two ways: commercially (revenue) and operationally (miles, fuel). With one row you can compute revenue per mile with no fact-to-fact join, and the revenue-doubling risk disappears. | Trip measures are summed; the latest trip supplies dimensions and status; `trip_id` is NULL for a multi-trip load. A load with no trip keeps a row (trip measures NULL); a trip with no load gets its own row (load measures NULL). Tests guard one row per load. | A trip needs its own dimensional attributes or fact grain (for example per-leg costing). Then split it back into a load fact and a trip fact. |
| **`fct_fleet_events`** | `fct_fuel_purchases` + `fct_maintenance` + `fct_safety_incidents` | All three are **events on a truck at a point in time**, with the same dimensions (truck, date, usually driver) and a cost. One table gives one place to analyse cost and risk per truck. | Wide table: measures that do not apply to a category are NULL (`gallons` on a safety incident). **Always filter by `event_category`** before using category-specific measures. `event_cost` is spend for Fuel and Maintenance but damage cost for Safety. | More event categories appear, or one category needs many extra columns. |

### 4.3 What was deliberately **not** merged

| Table(s) | Reason |
|---|---|
| `fct_delivery_events` stays separate | Different grain: several stops per load. Folding it into `fct_shipments` would repeat revenue once per stop. |
| `dim_facilities` and `dim_routes` | A facility is a *place*; a route is a *lane* (origin to destination) with a rate card. Different entities. |
| `dim_customers` and `dim_drivers` | Different entities with no shared attributes. |
| `dim_date` | A calendar is its own dimension, shared by every fact. |

### 4.4 Other design fixes made during the redesign

| Change | Why |
|---|---|
| Removed `trip_key` and `load_key` from the facts | They pointed at *other facts*, which invites double-counting joins. `trip_id` and `load_id` stay as plain degenerate columns. |
| Namespaced `event_id` in `fct_fleet_events` (`Fuel:F123`) | Ids from three source tables can never collide. |
| Per-category incremental watermark in `fct_fleet_events` | A silver table that loads later than another can never make rows get skipped. |
| `gold_build_timestamp()` used everywhere | Previously a mix with `CURRENT_TIMESTAMP`, which also made unit tests inconsistent. |
| Corrected `schema.yml` descriptions | Several descriptions said "NULL" or "inherited from the trip" where the code did something else. |

---

## 5. Conventions

| Topic | Rule |
|---|---|
| **Surrogate keys** | `MD5(natural_id)`, so keys are stable across rebuilds and facts compute them without a lookup. |
| **Unknown member** | Natural id `'-1'` in every dimension (`date_key = -1`). Facts use it instead of NULL. |
| **`'N/A'` vs `'Unknown'`** | `'N/A'` = the attribute does not apply (fuel type on a trailer). `'Unknown'` = it applies but the source value is missing. |
| **History** | All dimensions are **SCD Type 1**: current state only, attributes are overwritten. Age and tenure are computed at build time. |
| **Fact loading** | Incremental, `delete+insert` on the fact's primary key, filtered by `silver_loaded_at` against a watermark. Dimensions are full table rebuilds. |
| **Schema changes** | `on_schema_change = 'fail'`: adding or removing a column needs `dbt run --full-refresh` for that model. |
| **NULL measures** | NULL means unknown; it is never turned into 0. |
| **Additivity** | Additive measures are summed. Ratios (`average_mpg`, `average_speed_mph`, `price_per_gallon`, `idle_share_of_duration`, `labour_cost_per_hour`) are computed as `SUM(numerator) / SUM(denominator)`. |
| **PII** | Licence number is salted-hashed; date of birth and first/last name are dropped; fuel card is masked to its last 4 characters; incident free text is excluded. |
| **Tags** | Every model is tagged `gold`, plus `dimension` or `fact`. |

---

## 6. Source to target lineage

| Silver model(s) | Gold model |
|---|---|
| *(generated from `gold_date_start` / `gold_date_end` vars)* | `dim_date` |
| `customers` | `dim_customers` |
| `drivers` | `dim_drivers` |
| `trucks` + `trailers` | `dim_equipment` |
| `facilities` | `dim_facilities` |
| `routes` | `dim_routes` |
| `loads` + `trips` (rolled up per `load_id`, then full outer join) | `fct_shipments` |
| `delivery_events` (+ `trips` and `loads` to inherit driver, truck, customer) | `fct_delivery_events` |
| `fuel_purchases` + `maintenance_records` + `safety_incidents` | `fct_fleet_events` |

---

## 7. Example queries

All examples are PostgreSQL. Replace `gold.` with your schema name.

**1. Monthly revenue by customer**

```sql
SELECT d.year_month,
       c.customer_name,
       COUNT(*)                AS loads,
       SUM(f.revenue)          AS revenue,
       SUM(f.total_charges)    AS total_charges
FROM gold.fct_shipments f
JOIN gold.dim_date      d ON d.date_key     = f.load_date_key
JOIN gold.dim_customers c ON c.customer_key = f.customer_key
WHERE f.is_cancelled IS NOT TRUE
GROUP BY d.year_month, c.customer_name
ORDER BY d.year_month, revenue DESC;
```

**2. On-time % and detention by facility**

```sql
SELECT fa.facility_name,
       fa.facility_type,
       e.event_type,
       COUNT(*) AS events,
       ROUND(100.0 * COUNT(*) FILTER (WHERE e.on_time_flag)
             / NULLIF(COUNT(*) FILTER (WHERE e.on_time_flag IS NOT NULL), 0), 1) AS on_time_pct,
       ROUND(SUM(e.detention_hours), 1) AS detention_hours
FROM gold.fct_delivery_events e
JOIN gold.dim_facilities fa ON fa.facility_key = e.facility_key
GROUP BY fa.facility_name, fa.facility_type, e.event_type
ORDER BY on_time_pct;
```

**3. Truck scorecard per month: two facts side by side**
(each fact is aggregated first, then joined on the shared `truck_key` and `year_month`. Revenue is attributed to the dispatch month; loads that were never dispatched fall into the `Unknown` bucket.)

```sql
WITH ops AS (
    SELECT f.truck_key, d.year_month,
           SUM(f.revenue)               AS revenue,
           SUM(f.actual_distance_miles) AS miles
    FROM gold.fct_shipments f
    JOIN gold.dim_date d ON d.date_key = f.dispatch_date_key
    GROUP BY f.truck_key, d.year_month
),
cost AS (
    SELECT e.truck_key, d.year_month,
           SUM(e.event_cost) FILTER (WHERE e.event_category = 'Fuel')        AS fuel_cost,
           SUM(e.event_cost) FILTER (WHERE e.event_category = 'Maintenance') AS maintenance_cost,
           COUNT(*)          FILTER (WHERE e.event_category = 'Safety')      AS incidents
    FROM gold.fct_fleet_events e
    JOIN gold.dim_date d ON d.date_key = e.event_date_key
    GROUP BY e.truck_key, d.year_month
)
SELECT eq.equipment_id AS truck,
       COALESCE(o.year_month, c.year_month) AS year_month,
       o.revenue, o.miles, c.fuel_cost, c.maintenance_cost, c.incidents,
       ROUND((COALESCE(c.fuel_cost,0) + COALESCE(c.maintenance_cost,0)) / NULLIF(o.miles,0), 3) AS cost_per_mile
FROM ops o
FULL JOIN cost c ON c.truck_key = o.truck_key AND c.year_month = o.year_month
JOIN gold.dim_equipment eq ON eq.equipment_key = COALESCE(o.truck_key, c.truck_key)
ORDER BY truck, year_month;
```

---

## 8. Verify the models (quick check)

### 8.1 Run the dbt tests

```bash
dbt build --select tag:gold          # build and test all 9 models
dbt test  --select tag:gold          # tests only (keys, relationships, accepted values, ranges)
dbt test  --select test_type:unit    # unit tests (customer bands, haul type)
```

### 8.2 One-query health check

Run this once after a build. It returns one row per check with `PASS` / `FAIL`; **failures sort to the top**. A healthy gold layer returns only `PASS` rows.

It covers six things: row counts against silver, money / miles reconciliation against silver, duplicate primary keys, one Unknown member per dimension, orphan foreign keys, and the design assumptions the model relies on.

<details>
<summary><b>Click to expand the health-check query</b> (PostgreSQL; adjust the <code>silver</code> / <code>gold</code> schema names)</summary>

```sql
-- Gold layer health check: run once, read the FAIL rows first. Adjust the schema names (silver / gold) if yours differ.
WITH checks AS (
    -- 1. ROW COUNTS: gold must match silver (+1 for each Unknown member)
    SELECT 'dim_customers = silver.customers + 1' AS check_name,
           (SELECT COUNT(*) FROM silver.customers) + 1 AS expected,
           (SELECT COUNT(*) FROM gold.dim_customers)   AS actual
    UNION ALL
    SELECT 'dim_drivers = silver.drivers + 1',
           (SELECT COUNT(*) FROM silver.drivers) + 1,
           (SELECT COUNT(*) FROM gold.dim_drivers)
    UNION ALL
    SELECT 'dim_equipment = trucks + trailers + 1',
           (SELECT COUNT(*) FROM silver.trucks) + (SELECT COUNT(*) FROM silver.trailers) + 1,
           (SELECT COUNT(*) FROM gold.dim_equipment)
    UNION ALL
    SELECT 'dim_facilities = silver.facilities + 1',
           (SELECT COUNT(*) FROM silver.facilities) + 1,
           (SELECT COUNT(*) FROM gold.dim_facilities)
    UNION ALL
    SELECT 'dim_routes = silver.routes + 1',
           (SELECT COUNT(*) FROM silver.routes) + 1,
           (SELECT COUNT(*) FROM gold.dim_routes)
    UNION ALL
    SELECT 'dim_date = one row per day + 1',
           (SELECT MAX(date_day) - MIN(date_day) + 2 FROM gold.dim_date),
           (SELECT COUNT(*) FROM gold.dim_date)
    UNION ALL
    SELECT 'fct_shipments = loads + trips without a load',
           (SELECT COUNT(*) FROM silver.loads)
           + (SELECT COUNT(*) FROM silver.trips t WHERE NOT EXISTS
                (SELECT 1 FROM silver.loads l WHERE l.load_id = t.load_id)),
           (SELECT COUNT(*) FROM gold.fct_shipments)
    UNION ALL
    SELECT 'fct_delivery_events = silver.delivery_events',
           (SELECT COUNT(*) FROM silver.delivery_events),
           (SELECT COUNT(*) FROM gold.fct_delivery_events)
    UNION ALL
    SELECT 'fct_fleet_events = fuel + maintenance + safety',
           (SELECT COUNT(*) FROM silver.fuel_purchases)
           + (SELECT COUNT(*) FROM silver.maintenance_records)
           + (SELECT COUNT(*) FROM silver.safety_incidents),
           (SELECT COUNT(*) FROM gold.fct_fleet_events)

    UNION ALL

    -- 2. RECONCILIATION: money and miles must match silver (catches fan-out and lost rows)
    SELECT 'fct_shipments revenue = silver.loads',
           (SELECT COALESCE(SUM(revenue),0) FROM silver.loads),
           (SELECT COALESCE(SUM(revenue),0) FROM gold.fct_shipments)
    UNION ALL
    SELECT 'fct_shipments total_charges = silver.loads',
           (SELECT COALESCE(SUM(total_charges),0) FROM silver.loads),
           (SELECT COALESCE(SUM(total_charges),0) FROM gold.fct_shipments)
    UNION ALL
    SELECT 'fct_shipments miles = silver.trips',
           (SELECT COALESCE(SUM(actual_distance_miles),0) FROM silver.trips),
           (SELECT COALESCE(SUM(actual_distance_miles),0) FROM gold.fct_shipments)
    UNION ALL
    SELECT 'fleet Fuel cost = silver.fuel_purchases',
           (SELECT COALESCE(SUM(total_cost),0) FROM silver.fuel_purchases),
           (SELECT COALESCE(SUM(event_cost),0) FROM gold.fct_fleet_events WHERE event_category = 'Fuel')
    UNION ALL
    SELECT 'fleet Maintenance cost = silver.maintenance_records',
           (SELECT COALESCE(SUM(total_cost),0) FROM silver.maintenance_records),
           (SELECT COALESCE(SUM(event_cost),0) FROM gold.fct_fleet_events WHERE event_category = 'Maintenance')
    UNION ALL
    SELECT 'fleet Safety cost = silver.safety_incidents',
           (SELECT COALESCE(SUM(total_damage_cost),0) FROM silver.safety_incidents),
           (SELECT COALESCE(SUM(event_cost),0) FROM gold.fct_fleet_events WHERE event_category = 'Safety')
    UNION ALL
    SELECT 'delivery detention_minutes = silver',
           (SELECT COALESCE(SUM(detention_minutes),0) FROM silver.delivery_events),
           (SELECT COALESCE(SUM(detention_minutes),0) FROM gold.fct_delivery_events)

    UNION ALL

    -- 3. PRIMARY KEYS: no duplicates
    SELECT 'dim_date.date_key is unique', 0, COUNT(*) - COUNT(DISTINCT date_key) FROM gold.dim_date
    UNION ALL
    SELECT 'dim_customers.customer_key is unique', 0, COUNT(*) - COUNT(DISTINCT customer_key) FROM gold.dim_customers
    UNION ALL
    SELECT 'dim_drivers.driver_key is unique', 0, COUNT(*) - COUNT(DISTINCT driver_key) FROM gold.dim_drivers
    UNION ALL
    SELECT 'dim_equipment.equipment_key is unique', 0, COUNT(*) - COUNT(DISTINCT equipment_key) FROM gold.dim_equipment
    UNION ALL
    SELECT 'dim_facilities.facility_key is unique', 0, COUNT(*) - COUNT(DISTINCT facility_key) FROM gold.dim_facilities
    UNION ALL
    SELECT 'dim_routes.route_key is unique', 0, COUNT(*) - COUNT(DISTINCT route_key) FROM gold.dim_routes
    UNION ALL
    SELECT 'fct_shipments.shipment_key is unique', 0, COUNT(*) - COUNT(DISTINCT shipment_key) FROM gold.fct_shipments
    UNION ALL
    SELECT 'fct_delivery_events.event_key is unique', 0, COUNT(*) - COUNT(DISTINCT event_key) FROM gold.fct_delivery_events
    UNION ALL
    SELECT 'fct_fleet_events.event_key is unique', 0, COUNT(*) - COUNT(DISTINCT event_key) FROM gold.fct_fleet_events

    UNION ALL

    -- 4. UNKNOWN MEMBER: every dimension has exactly one
    SELECT 'dim_date has 1 Unknown row', 1, COUNT(*) FROM gold.dim_date WHERE date_key = -1
    UNION ALL
    SELECT 'dim_customers has 1 Unknown row', 1, COUNT(*) FROM gold.dim_customers WHERE customer_id = '-1'
    UNION ALL
    SELECT 'dim_drivers has 1 Unknown row', 1, COUNT(*) FROM gold.dim_drivers WHERE driver_id = '-1'
    UNION ALL
    SELECT 'dim_equipment has 1 Unknown row', 1, COUNT(*) FROM gold.dim_equipment WHERE equipment_id = '-1'
    UNION ALL
    SELECT 'dim_facilities has 1 Unknown row', 1, COUNT(*) FROM gold.dim_facilities WHERE facility_id = '-1'
    UNION ALL
    SELECT 'dim_routes has 1 Unknown row', 1, COUNT(*) FROM gold.dim_routes WHERE route_id = '-1'

    UNION ALL

    -- 5. ORPHAN FOREIGN KEYS: every fact key must exist in its dimension (details query below if this fails)
    SELECT 'fct_shipments: rows with an orphan FK', 0, COUNT(*)
    FROM gold.fct_shipments f
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_customers d WHERE d.customer_key = f.customer_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_routes d WHERE d.route_key = f.route_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.trailer_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.load_date_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.dispatch_date_key)
    UNION ALL
    SELECT 'fct_delivery_events: rows with an orphan FK', 0, COUNT(*)
    FROM gold.fct_delivery_events f
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_facilities d WHERE d.facility_key = f.facility_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_customers d WHERE d.customer_key = f.customer_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.scheduled_date_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.actual_date_key)
    UNION ALL
    SELECT 'fct_fleet_events: rows with an orphan FK', 0, COUNT(*)
    FROM gold.fct_fleet_events f
    WHERE NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
       OR NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.event_date_key)

    UNION ALL

     -- 6. DESIGN ASSUMPTIONS the model relies on
     SELECT 'multi-trip loads have one shipment row', 0, COUNT(*)
     FROM (
         SELECT x.load_id
         FROM (SELECT load_id FROM silver.trips WHERE load_id IS NOT NULL GROUP BY load_id HAVING COUNT(*) > 1) x
         JOIN gold.fct_shipments f ON f.load_id = x.load_id
         GROUP BY x.load_id
         HAVING COUNT(*) <> 1
     ) y
    UNION ALL
    SELECT 'truck_id and trailer_id never collide', 0, COUNT(*)
    FROM silver.trucks tr JOIN silver.trailers tl ON tl.trailer_id = tr.truck_id
    UNION ALL
    SELECT 'truck_key never points at a Trailer', 0, COUNT(*)
    FROM gold.fct_shipments f JOIN gold.dim_equipment e ON e.equipment_key = f.truck_key
    WHERE e.equipment_type = 'Trailer'
    UNION ALL
    SELECT 'trailer_key never points at a Truck', 0, COUNT(*)
    FROM gold.fct_shipments f JOIN gold.dim_equipment e ON e.equipment_key = f.trailer_key
    WHERE e.equipment_type = 'Truck'
    UNION ALL
    SELECT 'fleet event_category is Fuel/Maintenance/Safety', 0, COUNT(*)
    FROM gold.fct_fleet_events WHERE event_category NOT IN ('Fuel','Maintenance','Safety')
    UNION ALL
    SELECT 'no raw fuel card numbers in gold', 0, COUNT(*)
    FROM gold.fct_fleet_events WHERE LENGTH(fuel_card_masked) > 4 AND fuel_card_masked NOT LIKE '%*%'
)
SELECT check_name,
       expected,
       actual,
       CASE WHEN expected = actual THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks
ORDER BY (expected = actual), check_name;   -- FAIL rows sort first
```

</details>

### 8.3 If a check fails

| Failing check | What it means | What to do |
|---|---|---|
| Row count of a dimension | Dimension not rebuilt, or silver changed after the build | Re-run that dimension. |
| `fct_shipments` row count, revenue, or `shipment_key` unique | The trip rollup produced more than one row for a load, or duplicated a `load_id` | Check "multi-trip loads have one shipment row" and the `unique` tests on `load_id`, `trip_id` and `shipment_key`. |
| Fleet cost reconciliation (Fuel / Maintenance / Safety) | Incremental watermark skipped rows, or a silver table was reloaded | `dbt run --full-refresh --select fct_fleet_events`. |
| Orphan FK | A fact references an id missing from its dimension (silver data issue) | Run the details query below to see which key, then check the silver dimension load. |
| Unknown row is not exactly 1 | Dimension build is wrong or incomplete | Re-run the dimension; check the `UNION ALL` Unknown row. |
| `truck_id` and `trailer_id` collide | A truck and a trailer share an id, so they would share a key | Prefix ids with the equipment type inside `dim_equipment` and the facts. |
| `truck_key` points at a Trailer (or the reverse) | A source id is on the wrong side | Fix the silver data. |
| Raw fuel card numbers | Masking macro not applied | Check `gold_mask_tail` in `fct_fleet_events`. |

<details>
<summary><b>Orphan details: which foreign key is broken?</b></summary>

```sql
-- Which FK is broken? (only the ones with orphan_rows > 0 matter)
SELECT * FROM (
SELECT 'fct_shipments.customer_key -> dim_customers' AS fk, COUNT(*) AS orphan_rows
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_customers d WHERE d.customer_key = f.customer_key)
UNION ALL
SELECT 'fct_shipments.route_key -> dim_routes', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_routes d WHERE d.route_key = f.route_key)
UNION ALL
SELECT 'fct_shipments.driver_key -> dim_drivers', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
UNION ALL
SELECT 'fct_shipments.truck_key -> dim_equipment', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
UNION ALL
SELECT 'fct_shipments.trailer_key -> dim_equipment', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.trailer_key)
UNION ALL
SELECT 'fct_shipments.load_date_key -> dim_date', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.load_date_key)
UNION ALL
SELECT 'fct_shipments.dispatch_date_key -> dim_date', COUNT(*)
FROM gold.fct_shipments f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.dispatch_date_key)
UNION ALL
SELECT 'fct_delivery_events.facility_key -> dim_facilities', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_facilities d WHERE d.facility_key = f.facility_key)
UNION ALL
SELECT 'fct_delivery_events.driver_key -> dim_drivers', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
UNION ALL
SELECT 'fct_delivery_events.truck_key -> dim_equipment', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
UNION ALL
SELECT 'fct_delivery_events.customer_key -> dim_customers', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_customers d WHERE d.customer_key = f.customer_key)
UNION ALL
SELECT 'fct_delivery_events.scheduled_date_key -> dim_date', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.scheduled_date_key)
UNION ALL
SELECT 'fct_delivery_events.actual_date_key -> dim_date', COUNT(*)
FROM gold.fct_delivery_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.actual_date_key)
UNION ALL
SELECT 'fct_fleet_events.truck_key -> dim_equipment', COUNT(*)
FROM gold.fct_fleet_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_equipment d WHERE d.equipment_key = f.truck_key)
UNION ALL
SELECT 'fct_fleet_events.driver_key -> dim_drivers', COUNT(*)
FROM gold.fct_fleet_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_drivers d WHERE d.driver_key = f.driver_key)
UNION ALL
SELECT 'fct_fleet_events.event_date_key -> dim_date', COUNT(*)
FROM gold.fct_fleet_events f WHERE NOT EXISTS (SELECT 1 FROM gold.dim_date d WHERE d.date_key = f.event_date_key)
) x WHERE orphan_rows > 0 ORDER BY orphan_rows DESC;
```

</details>

---

## 9. Known limitations

| Limitation | Effect | Possible later fix |
|---|---|---|
| `-1` means both "unknown" and "not applicable / not yet happened" | A stop that has not happened yet (`actual_date_key = -1`) looks the same as a missing date | Add separate `Not applicable` / `Pending` members |
| Type 1 dimensions keep no history | Old facts always show today's driver, truck or customer attributes | Move to Type 2 for the attributes that matter |
| Volatile attributes live in a dimension (`current_location`, equipment `status`) | Overwritten on every build | Track them in a snapshot fact |
| `age_years` / `age_band` are computed at build time | A driver's age band is not "age at the time of the incident" | Compute age at event time in the fact |
| Status / type text sits in the facts (`load_status`, `event_type`, ...) and city / state repeat in two facts | Less "pure" than a star with junk and location dimensions | Add `dim_location` or a junk dimension if reporting needs it |
| `fct_fleet_events` is wide with NULLs | Must filter by `event_category` | Split back by category if columns keep growing |

---
