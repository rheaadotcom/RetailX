
CREATE OR REPLACE VIEW vw_activity_validation AS

WITH extracted AS (
    SELECT
        raw_id,
        file_id,
        source_row,

        TRIM(JSON_VALUE(raw_payload, '$.event_id'))
            AS event_id,

        TRIM(JSON_VALUE(raw_payload, '$.customer_id'))
            AS customer_id,

        JSON_VALUE(raw_payload, '$.event_ts')
            AS event_ts,

        TRIM(JSON_VALUE(raw_payload, '$.event_type'))
            AS event_type,

        JSON_VALUE(raw_payload, '$.device.os')
            AS device_os,

        JSON_VALUE(raw_payload, '$.device.type')
            AS device_type,

        JSON_VALUE(raw_payload, '$.context.campaign')
            AS context_campaign,

        JSON_VALUE(raw_payload, '$.context.source')
            AS context_source

    FROM raw_customer_activity
),

converted AS (
    SELECT e.*,

        COALESCE(
            CAST(
                SYS_EXTRACT_UTC(
                    TO_TIMESTAMP_TZ(
                        REPLACE(event_ts, 'Z', '+00:00')
                        DEFAULT NULL ON CONVERSION ERROR,
                        'YYYY-MM-DD"T"HH24:MI:SSTZH:TZM'
                    )
                ) AS TIMESTAMP
            ),
            CAST(
                SYS_EXTRACT_UTC(
                    TO_TIMESTAMP_TZ(
                        REPLACE(event_ts, 'Z', '+00:00')
                        DEFAULT NULL ON CONVERSION ERROR,
                        'YYYY-MM-DD"T"HH24:MI:SS.FFTZH:TZM'
                    )
                ) AS TIMESTAMP
            ),
            TO_TIMESTAMP(
                event_ts DEFAULT NULL ON CONVERSION ERROR,
                'YYYY-MM-DD HH24:MI:SS'
            ),
            TO_TIMESTAMP(
                event_ts DEFAULT NULL ON CONVERSION ERROR,
                'YYYY-MM-DD"T"HH24:MI:SS'
            )
        ) AS event_timestamp

    FROM extracted e
),

validated AS (
    SELECT c.*,

        CASE
            WHEN event_id IS NULL
                THEN 'MISSING_EVENT_ID'

            WHEN LENGTHB(event_id) > 100
                THEN 'INVALID_EVENT_ID'

            WHEN event_timestamp IS NULL
                THEN 'INVALID_EVENT_TIMESTAMP'

            WHEN event_type IS NULL
                OR LENGTHB(event_type) > 100
                THEN 'INVALID_EVENT_TYPE'

            WHEN customer_id IS NOT NULL
                AND NOT EXISTS (
                    SELECT 1
                    FROM silver_customers s
                    WHERE s.customer_id = c.customer_id
                )
                THEN 'UNKNOWN_ACTIVITY_CUSTOMER'

            WHEN LENGTHB(device_os) > 100
                OR LENGTHB(device_type) > 100
                OR LENGTHB(context_campaign) > 255
                OR LENGTHB(context_source) > 255
                THEN 'INVALID_ACTIVITY_ATTRIBUTE'

            ELSE NULL

        END AS validation_error

    FROM converted c
),

ranked AS (
    SELECT v.*,

        ROW_NUMBER() OVER (
            PARTITION BY event_id
            ORDER BY
                CASE
                    WHEN validation_error IS NULL THEN 0
                    ELSE 1
                END,
                raw_id
        ) AS duplicate_rank

    FROM validated v
)

SELECT ranked.*,

    CASE
        WHEN validation_error IS NOT NULL
            THEN validation_error
        WHEN duplicate_rank > 1
            THEN 'DUPLICATE_EVENT'
        ELSE NULL
    END AS rejection_reason

FROM ranked
