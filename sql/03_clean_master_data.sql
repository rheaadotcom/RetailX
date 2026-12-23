
CREATE OR REPLACE PROCEDURE clean_master_data AS

    PROCEDURE clean_entity(
        p_raw_table VARCHAR2,
        p_silver_table VARCHAR2,
        p_id_column VARCHAR2,
        p_payload_column VARCHAR2
    ) AS

        v_sql VARCHAR2(32767);
        v_source NUMBER;
        v_accepted NUMBER;
        v_rejected NUMBER;
        v_run_id VARCHAR2(64);

        v_raw VARCHAR2(128);
        v_silver VARCHAR2(128);
        v_id VARCHAR2(128);
        v_payload VARCHAR2(128);
        v_key VARCHAR2(1000);

    BEGIN

        v_raw := DBMS_ASSERT.SIMPLE_SQL_NAME(p_raw_table);
        v_silver := DBMS_ASSERT.SIMPLE_SQL_NAME(p_silver_table);
        v_id := DBMS_ASSERT.SIMPLE_SQL_NAME(p_id_column);
        v_payload := DBMS_ASSERT.SIMPLE_SQL_NAME(p_payload_column);

        v_key := 'TRIM(JSON_VALUE(raw_payload, ''$.'
                 || v_id
                 || ''' RETURNING VARCHAR2(4000) NULL ON ERROR))';

        v_run_id := RAWTOHEX(SYS_GUID());

        EXECUTE IMMEDIATE
            'SELECT COUNT(*) FROM ' || v_raw
            INTO v_source;

        INSERT INTO silver_processing_log (
            run_id,
            source_table,
            source_records,
            status
        )
        VALUES (
            v_run_id,
            v_raw,
            v_source,
            'RUNNING'
        );

        -- Insert valid records, keeping the first
        -- occurrence of each business key.

        v_sql :=
            'MERGE INTO ' || v_silver || ' target
             USING (
                 SELECT raw_id, raw_payload, entity_id
                 FROM (
                     SELECT raw_id,
                            raw_payload,
                            ' || v_key || ' AS entity_id,
                            ROW_NUMBER() OVER (
                                PARTITION BY ' || v_key || '
                                ORDER BY raw_id
                            ) AS rn
                     FROM ' || v_raw || '
                 )
                 WHERE rn = 1
                   AND entity_id IS NOT NULL
                   AND LENGTHB(entity_id) <= 100
             ) source
             ON (target.' || v_id || ' = source.entity_id)
             WHEN NOT MATCHED THEN
                 INSERT (
                     ' || v_id || ',
                     raw_id,
                     ' || v_payload || '
                 )
                 VALUES (
                     source.entity_id,
                     source.raw_id,
                     source.raw_payload
                 )';

        EXECUTE IMMEDIATE v_sql;

        -- Log invalid IDs and duplicate records.
        -- NOT EXISTS prevents repeated reject entries.

        v_sql :=
            'INSERT INTO etl_reject_log (
                 file_id,
                 source_row,
                 reason_code,
                 reason_detail,
                 raw_payload
             )
             SELECT file_id,
                    source_row,
                    reason_code,
                    ''Master data validation failed'',
                    raw_payload
             FROM (
                 SELECT file_id,
                        source_row,
                        raw_payload,
                        CASE
                            WHEN entity_id IS NULL
                                THEN ''MISSING_ID''
                            WHEN LENGTHB(entity_id) > 100
                                THEN ''INVALID_ID_LENGTH''
                            WHEN rn > 1
                                THEN ''DUPLICATE_ID''
                        END AS reason_code
                 FROM (
                     SELECT file_id,
                            source_row,
                            raw_payload,
                            ' || v_key || ' AS entity_id,
                            ROW_NUMBER() OVER (
                                PARTITION BY ' || v_key || '
                                ORDER BY raw_id
                            ) AS rn
                     FROM ' || v_raw || '
                 )
             ) rejected
             WHERE reason_code IS NOT NULL
               AND NOT EXISTS (
                   SELECT 1
                   FROM etl_reject_log existing
                   WHERE existing.file_id = rejected.file_id
                     AND existing.source_row = rejected.source_row
                     AND existing.reason_code = rejected.reason_code
               )';

        EXECUTE IMMEDIATE v_sql;

        EXECUTE IMMEDIATE
            'SELECT COUNT(*) FROM ' || v_silver
            INTO v_accepted;

        v_rejected := v_source - v_accepted;

        UPDATE silver_processing_log
        SET accepted_records = v_accepted,
            rejected_records = v_rejected,
            status = 'COMPLETED',
            completed_at = SYSTIMESTAMP
        WHERE run_id = v_run_id;

        DBMS_OUTPUT.PUT_LINE(
            v_raw ||
            ' | Source: ' || v_source ||
            ' | Accepted: ' || v_accepted ||
            ' | Rejected: ' || v_rejected
        );

    END clean_entity;

BEGIN

    clean_entity(
        'raw_customers',
        'silver_customers',
        'customer_id',
        'customer_payload'
    );

    clean_entity(
        'raw_products',
        'silver_products',
        'product_id',
        'product_payload'
    );

    clean_entity(
        'raw_stores',
        'silver_stores',
        'store_id',
        'store_payload'
    );

    clean_entity(
        'raw_suppliers',
        'silver_suppliers',
        'supplier_id',
        'supplier_payload'
    );

END clean_master_data;
