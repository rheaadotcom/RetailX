
import oracledb
import getpass

with oracledb.connect(
    user="SYSTEM",
    password=getpass.getpass("Enter SYSTEM password: "),
    dsn="localhost:1521/FREEPDB1"
) as conn:

    with conn.cursor() as cur:

        print("[INFO] Checking existing quota...")

        cur.execute("""
            SELECT username, tablespace_name,
                   ROUND(bytes / 1048576, 2),
                   ROUND(max_bytes / 1048576, 2)
            FROM dba_ts_quotas
            WHERE username = 'RETAILX'
        """)

        for row in cur:
            print(row)

        cur.execute("""
            ALTER USER RETAILX
            QUOTA UNLIMITED ON USERS
        """)

        print("[SUCCESS] RETAILX quota updated")

        cur.execute("""
            SELECT username, tablespace_name,
                   bytes, max_bytes
            FROM dba_ts_quotas
            WHERE username = 'RETAILX'
              AND tablespace_name = 'USERS'
        """)

        for row in cur:
            print(row)

        print("[SUCCESS] Oracle quota fix completed")
