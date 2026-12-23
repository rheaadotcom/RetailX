
CREATE OR REPLACE PROCEDURE clean_sales AS

    v_run_id VARCHAR2(64);
    v_source NUMBER;
    v_staged NUMBER;
    v_accepted NUMBER;
    v_rejected NUMBER;

BEGIN

    v_run_id := RAWTOHEX(SYS_GUID());

    SELECT COUNT(*) INTO v_source
    FROM raw_sales;

    SELECT COUNT(*) INTO v_staged
    FROM stg_sales_validated;

    IF v_source = 0 OR v_source != v_staged THEN
        RAISE_APPLICATION_ERROR(
            -20001, 'Staging reconciliation failed'
        );
    END IF;

    INSERT INTO silver_processing_log (
        run_id, source_table,
        source_records, status
    )
    VALUES (
        v_run_id, 'RAW_SALES',
        v_source, 'RUNNING'
    );

    MERGE INTO silver_sales target
    USING (
        SELECT *
        FROM stg_sales_validated
        WHERE rejection_reason IS NULL
    ) source

    ON (
        target.transaction_id = source.transaction_id
    )

    WHEN NOT MATCHED THEN
        INSERT (
            transaction_id,
            transaction_ts,
            store_id,
            customer_id,
            product_id,
            quantity,
            unit_price,
            discount_pct,
            payment_method,
            channel,
            gross_amount,
            net_amount,
            raw_id
        )
        VALUES (
            source.transaction_id,
            source.transaction_ts,
            source.store_id,
            source.customer_id,
            source.product_id,
            source.quantity,
            source.unit_price,
            source.discount_pct,
            source.payment_method,
            source.channel,
            source.gross_amount,
            source.net_amount,
            source.raw_id
        );

    INSERT INTO etl_reject_log (
        file_id,
        source_row,
        reason_code,
        reason_detail,
        raw_payload
    )
    SELECT
        s.file_id,
        s.source_row,
        s.rejection_reason,
        'Silver sales validation failed',
        r.raw_payload

    FROM stg_sales_validated s
    JOIN raw_sales r
        ON r.raw_id = s.raw_id

    WHERE s.rejection_reason IS NOT NULL

    AND NOT EXISTS (
        SELECT 1
        FROM etl_reject_log e
        WHERE e.file_id = s.file_id
          AND e.source_row = s.source_row
          AND e.reason_code = s.rejection_reason
    );

    SELECT COUNT(*) INTO v_accepted
    FROM silver_sales;

    SELECT COUNT(*) INTO v_rejected
    FROM stg_sales_validated
    WHERE rejection_reason IS NOT NULL;

    IF v_source != v_accepted + v_rejected THEN
        RAISE_APPLICATION_ERROR(
            -20002, 'Sales reconciliation failed'
        );
    END IF;

    UPDATE silver_processing_log
    SET accepted_records = v_accepted,
        rejected_records = v_rejected,
        status = 'COMPLETED',
        completed_at = SYSTIMESTAMP
    WHERE run_id = v_run_id;

END clean_sales;