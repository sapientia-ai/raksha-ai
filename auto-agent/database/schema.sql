
-- ==========================================
-- AUTOMOTIVE ENGINEERING ISSUE INVESTIGATION
-- DATABASE SCHEMA
-- Version: 1
-- ==========================================


-- ==========================================
-- 1. VEHICLE MASTER TABLE
-- ==========================================

CREATE TABLE IF NOT EXISTS vehicles (

    vehicle_id INTEGER PRIMARY KEY AUTOINCREMENT,

    make TEXT NOT NULL
        CHECK (length(trim(make)) > 0),

    model TEXT NOT NULL
        CHECK (length(trim(model)) > 0),

    model_year INTEGER NOT NULL
        CHECK (model_year BETWEEN 1900 AND 2100),

    vehicle_category TEXT NOT NULL
        CHECK (length(trim(vehicle_category)) > 0),

    created_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (
        make,
        model,
        model_year,
        vehicle_category
    )
);


-- ==========================================
-- 2. VEHICLE SYSTEM MASTER TABLE
-- ==========================================

CREATE TABLE IF NOT EXISTS vehicle_systems (

    system_id INTEGER PRIMARY KEY AUTOINCREMENT,

    system_name TEXT NOT NULL
        CHECK (length(trim(system_name)) > 0),

    component TEXT NOT NULL
        CHECK (length(trim(component)) > 0),

    description TEXT,

    UNIQUE (
        system_name,
        component
    )
);


-- ==========================================
-- 3. INVESTIGATION CASES
-- ==========================================

CREATE TABLE IF NOT EXISTS investigation_cases (

    case_id TEXT PRIMARY KEY NOT NULL
        CHECK (length(trim(case_id)) > 0),

    vehicle_id INTEGER NOT NULL,

    system_id INTEGER NOT NULL,

    issue_title TEXT NOT NULL
        CHECK (length(trim(issue_title)) > 0),

    issue_description TEXT NOT NULL
        CHECK (length(trim(issue_description)) > 0),

    operating_conditions TEXT,

    severity TEXT NOT NULL
        CHECK (
            severity IN (
                'critical',
                'high',
                'medium',
                'low'
            )
        ),

    root_cause TEXT,

    root_cause_status TEXT NOT NULL
        DEFAULT 'unknown'
        CHECK (
            root_cause_status IN (
                'unknown',
                'hypothesized',
                'confirmed'
            )
        ),

    corrective_action TEXT,

    status TEXT NOT NULL
        DEFAULT 'open'
        CHECK (
            status IN (
                'open',
                'investigating',
                'resolved',
                'closed'
            )
        ),

    source_type TEXT NOT NULL
        DEFAULT 'synthetic'
        CHECK (
            source_type IN (
                'synthetic',
                'user_reported'
            )
        ),

    created_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        root_cause_status = 'unknown'
        OR (
            root_cause IS NOT NULL
            AND length(trim(root_cause)) > 0
        )
    ),

    FOREIGN KEY (vehicle_id)
        REFERENCES vehicles(vehicle_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (system_id)
        REFERENCES vehicle_systems(system_id)
        ON DELETE RESTRICT
);


-- ==========================================
-- 4. CASE STANDARD REFERENCES
-- ==========================================

CREATE TABLE IF NOT EXISTS case_standard_references (

    reference_id INTEGER PRIMARY KEY AUTOINCREMENT,

    case_id TEXT NOT NULL,

    standard_id TEXT NOT NULL
        CHECK (length(trim(standard_id)) > 0),

    clause TEXT NOT NULL
        DEFAULT '',

    relevance_note TEXT,

    verification_status TEXT NOT NULL
        DEFAULT 'candidate'
        CHECK (
            verification_status IN (
                'candidate',
                'reviewed'
            )
        ),

    FOREIGN KEY (case_id)
        REFERENCES investigation_cases(case_id)
        ON DELETE CASCADE,

    UNIQUE (
        case_id,
        standard_id,
        clause
    )
);


-- ==========================================
-- 5. DATABASE INDEXES
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_cases_vehicle
    ON investigation_cases(vehicle_id);

CREATE INDEX IF NOT EXISTS idx_cases_system
    ON investigation_cases(system_id);

CREATE INDEX IF NOT EXISTS idx_cases_severity
    ON investigation_cases(severity);

CREATE INDEX IF NOT EXISTS idx_cases_status
    ON investigation_cases(status);

CREATE INDEX IF NOT EXISTS idx_cases_created_at
    ON investigation_cases(created_at);

CREATE INDEX IF NOT EXISTS idx_standard_reference
    ON case_standard_references(standard_id);
