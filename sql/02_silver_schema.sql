
CREATE TABLE silver_customers (
    customer_id VARCHAR2(100) PRIMARY KEY,
    raw_id NUMBER NOT NULL,
    customer_payload CLOB NOT NULL,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (raw_id)
        REFERENCES raw_customers(raw_id)
);

CREATE TABLE silver_products (
    product_id VARCHAR2(100) PRIMARY KEY,
    raw_id NUMBER NOT NULL,
    product_payload CLOB NOT NULL,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (raw_id)
        REFERENCES raw_products(raw_id)
);

CREATE TABLE silver_stores (
    store_id VARCHAR2(100) PRIMARY KEY,
    raw_id NUMBER NOT NULL,
    store_payload CLOB NOT NULL,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (raw_id)
        REFERENCES raw_stores(raw_id)
);

CREATE TABLE silver_suppliers (
    supplier_id VARCHAR2(100) PRIMARY KEY,
    raw_id NUMBER NOT NULL,
    supplier_payload CLOB NOT NULL,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    FOREIGN KEY (raw_id)
        REFERENCES raw_suppliers(raw_id)
);

CREATE TABLE silver_sales (
    transaction_id VARCHAR2(100) PRIMARY KEY,
    transaction_ts TIMESTAMP NOT NULL,
    store_id VARCHAR2(100) NOT NULL,
    product_id VARCHAR2(100) NOT NULL,
    customer_id VARCHAR2(100),
    quantity NUMBER(10) NOT NULL,
    unit_price NUMBER(18,4) NOT NULL,
    discount_pct NUMBER(10,6) NOT NULL,
    payment_method VARCHAR2(50) NOT NULL,
    channel VARCHAR2(50) NOT NULL,
    gross_amount NUMBER(18,2) NOT NULL,
    net_amount NUMBER(18,2) NOT NULL,
    raw_id NUMBER NOT NULL UNIQUE,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,

    CONSTRAINT fk_silver_sales_store
        FOREIGN KEY (store_id)
        REFERENCES silver_stores(store_id),

    CONSTRAINT fk_silver_sales_product
        FOREIGN KEY (product_id)
        REFERENCES silver_products(product_id),

    CONSTRAINT fk_silver_sales_customer
        FOREIGN KEY (customer_id)
        REFERENCES silver_customers(customer_id),

    CONSTRAINT fk_silver_sales_raw
        FOREIGN KEY (raw_id)
        REFERENCES raw_sales(raw_id),

    CONSTRAINT chk_silver_quantity
        CHECK (quantity > 0),

    CONSTRAINT chk_silver_price
        CHECK (unit_price >= 0),

    CONSTRAINT chk_silver_discount
        CHECK (discount_pct BETWEEN 0 AND 1),

    CONSTRAINT chk_silver_gross
        CHECK (gross_amount >= 0),

    CONSTRAINT chk_silver_net
        CHECK (net_amount >= 0)
);

CREATE TABLE silver_customer_activity (
    event_id VARCHAR2(100) PRIMARY KEY,
    customer_id VARCHAR2(100),
    event_timestamp TIMESTAMP NOT NULL,
    event_type VARCHAR2(100) NOT NULL,
    device_os VARCHAR2(100),
    device_type VARCHAR2(100),
    context_campaign VARCHAR2(255),
    context_source VARCHAR2(255),
    raw_id NUMBER NOT NULL UNIQUE,
    processed_at TIMESTAMP DEFAULT SYSTIMESTAMP,

    FOREIGN KEY (raw_id)
        REFERENCES raw_customer_activity(raw_id)
);

CREATE TABLE silver_processing_log (
    run_id VARCHAR2(64) PRIMARY KEY,
    source_table VARCHAR2(100),
    source_records NUMBER DEFAULT 0,
    accepted_records NUMBER DEFAULT 0,
    rejected_records NUMBER DEFAULT 0,
    status VARCHAR2(20),
    started_at TIMESTAMP DEFAULT SYSTIMESTAMP,
    completed_at TIMESTAMP,
    error_message VARCHAR2(4000)
);

CREATE INDEX idx_silver_sales_date
    ON silver_sales(transaction_ts);

CREATE INDEX idx_silver_sales_product
    ON silver_sales(product_id);

CREATE INDEX idx_silver_sales_store
    ON silver_sales(store_id);

CREATE INDEX idx_silver_sales_customer
    ON silver_sales(customer_id);

CREATE INDEX idx_silver_activity_customer
    ON silver_customer_activity(customer_id);
