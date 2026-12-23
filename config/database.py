
import os
from pathlib import Path

import oracledb
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

load_dotenv(ROOT / ".env")


def get_connection():

    return oracledb.connect(
        user=os.environ["ORACLE_USER"],
        password=os.environ["ORACLE_PASSWORD"],
        dsn=os.environ["ORACLE_DSN"]
    )


if __name__ == "__main__":

    with get_connection() as connection:

        with connection.cursor() as cursor:

            cursor.execute("""
                SELECT USER,
                       SYS_CONTEXT('USERENV', 'CON_NAME')
                FROM dual
            """)

            user, database = cursor.fetchone()

            print("[SUCCESS] Oracle connected")
            print("User:", user)
            print("Database:", database)
            print("Version:", connection.version)
