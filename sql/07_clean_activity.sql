
CREATE OR REPLACE PROCEDURE clean_activity AS

    v_run_id VARCHAR2(64);
    v_source NUMBER;
    v_accepted NUMBER;
    v_rejected NUMBER;

BEGIN

    v_run_id := RAWTOHEX(SYS_GUID());

    SELECT COUNT(*) INTO v_source
    FROM raw_customer_activity;

    INSERT INTO silver_processing_log (
        run_id, source_table,
        source_records, status
    )
    VALUES (
        v_run_id, 'RAW_CUSTOMER_ACTIVITY',
        v_source, 'RUNNING'
    );

    MERGE INTO silver_customer_activity target

    USING (
        SELECT *
        FROM vw_activity_validation
        WHERE rejection_reason IS NULL
    ) source

    ON (target.event_id = source.event_id)

    WHEN NOT MATCHED THEN
        INSERT (
            event_id,
            customer_id,
            event_timestamp,
            event_type,
            device_os,
            device_type,
            context_campaign,
            context_source,
            raw_id
        )
        VALUES (
            source.event_id,
            source.customer_id,
            source.event_timestamp,
            source.event_type,
            source.device_os,
            source.device_type,
            source.context_campaign,
            source.context_source,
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
        v.file_id,
        v.source_row,
        v.rejection_reason,
        'Activity validation failed',
        r.raw_payload

    FROM vw_activity_validation v
    JOIN raw_customer_activity r
        ON r.raw_id = v.raw_id

    WHERE v.rejection_reason IS NOT NULL

    AND NOT EXISTS (
        SELECT 1
        FROM etl_reject_log e
        WHERE e.file_id = v.file_id
          AND e.source_row = v.source_row
          AND e.reason_code = v.rejection_reason
    );

    SELECT COUNT(*) INTO v_accepted
    FROM silver_customer_activity;

    SELECT COUNT(*) INTO v_rejected
    FROM vw_activity_validation
    WHERE rejection_reason IS NOT NULL;

    IF v_source != v_accepted + v_rejected THEN
        RAISE_APPLICATION_ERROR(
            -20002, 'Activity reconciliation failed'
        );
    END IF;

    UPDATE silver_processing_log
    SET accepted_records = v_accepted,
        rejected_records = v_rejected,
        status = 'COMPLETED',
        completed_at = SYSTIMESTAMP
    WHERE run_id = v_run_id;

END clean_activity;
