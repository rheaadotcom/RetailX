
import getpass
import re
import oracledb

DSN = "localhost:1521/FREEPDB1"

admin_password = getpass.getpass(
    "Enter Oracle SYSTEM password: "
)

retailx_password = getpass.getpass(
    "Create RetailX database password: "
)

if not re.fullmatch(
    r"[A-Za-z0-9_!#@$%]{12,64}", retailx_password
):
    raise ValueError(
        "Use a password of 12-64 supported characters."
    )

with oracledb.connect(
    user="SYSTEM",
    password=admin_password,
    dsn=DSN
) as connection:

    with connection.cursor() as cursor:

        cursor.execute(
            "SELECT username FROM dba_users "
            "WHERE username = 'RETAILX'"
        )

        if cursor.fetchone():
            print("[INFO] RETAILX user already exists")
        else:
            cursor.execute(
                f'CREATE USER RETAILX IDENTIFIED BY '
                f'"{retailx_password}" '
                'DEFAULT TABLESPACE USERS '
                'QUOTA 500M ON USERS'
            )

            print("[SUCCESS] RETAILX user created")

        cursor.execute("""
            GRANT CREATE SESSION,
                  CREATE TABLE,
                  CREATE VIEW,
                  CREATE SEQUENCE,
                  CREATE PROCEDURE,
                  CREATE TRIGGER
            TO RETAILX
        """)

        print("[SUCCESS] Permissions granted")

print("[SUCCESS] Oracle setup completed")
