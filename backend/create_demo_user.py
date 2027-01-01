import getpass
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from pwdlib import PasswordHash


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

USERNAME = "demo_senior"
ROLE = "senior_reviewer"


def main():
    first_password = getpass.getpass("Choose a password (12+ characters): ")
    second_password = getpass.getpass("Enter the password again: ")

    if len(first_password) < 12:
        raise SystemExit("Password must be at least 12 characters long.")

    if first_password != second_password:
        raise SystemExit("The passwords did not match. Run the script again.")

    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise SystemExit(
            "Database settings are missing from the root .env file: "
            + ", ".join(missing)
        )

    password_hash = PasswordHash.recommended().hash(first_password)

    with psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (username, password_hash, role, is_active)
                VALUES (%s, %s, %s, true)
                ON CONFLICT (username)
                DO UPDATE SET
                    password_hash = EXCLUDED.password_hash,
                    role = EXCLUDED.role,
                    is_active = true
                """,
                (USERNAME, password_hash, ROLE),
            )

    print(f"Created or updated account: {USERNAME} ({ROLE})")
    print("The password was stored as a hash.")


if __name__ == "__main__":
    main()