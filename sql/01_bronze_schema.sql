
CREATE TABLE etl_batch_log (
    batch_id VARCHAR2(64) PRIMARY KEY,
    started_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    completed_at TIMESTAMP,
    status VARCHAR2(20) DEFAULT 'RUNNING',
    total_files NUMBER DEFAULT 0,
    total_records NUMBER DEFAULT 0,
    error_message VARCHAR2(4000)
);

CREATE TABLE etl_file_registry (
    file_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    batch_id VARCHAR2(64) NOT NULL,
    file_name VARCHAR2(500) NOT NULL,
    file_hash VARCHAR2(64) NOT NULL UNIQUE,
    target_table VARCHAR2(100),
    record_count NUMBER DEFAULT 0,
    status VARCHAR2(20),
    loaded_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (batch_id)
        REFERENCES etl_batch_log(batch_id)
);

CREATE TABLE raw_sales (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE raw_customers (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE raw_products (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE raw_stores (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE raw_suppliers (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE raw_customer_activity (
    raw_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER NOT NULL,
    source_row NUMBER NOT NULL,
    raw_payload CLOB NOT NULL,
    ingested_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id),
    UNIQUE (file_id, source_row)
);

CREATE TABLE etl_reject_log (
    reject_id NUMBER GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,
    file_id NUMBER,
    source_row NUMBER,
    reason_code VARCHAR2(100),
    reason_detail VARCHAR2(4000),
    raw_payload CLOB,
    rejected_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (file_id)
        REFERENCES etl_file_registry(file_id)
);
