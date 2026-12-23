import oracledb
import getpass

with oracledb.connect(
    user="SYSTEM",
    password=getpass.getpass("Password: "),
    dsn="localhost:1521/FREEPDB1"
) as conn:

    with conn.cursor() as cur:
        cur.execute("""
            SELECT sid, status, event, wait_class, sql_id
            FROM v$session
            WHERE username = 'RETAILX'
        """)

        for row in cur:
            print(row)