"""Interactively create the first FACTORA administrator account."""

import getpass

from pymongo.errors import PyMongoError

from backend.config import BackendConfig
from backend.database.connection import DatabaseManager
from backend.errors import APIError
from backend.services.auth_service import AuthService


def main() -> int:
    config = BackendConfig.from_env()
    manager = DatabaseManager(
        uri=config.mongodb_uri,
        database_name=config.mongodb_database,
        connect_timeout_ms=config.mongodb_connect_timeout_ms,
        server_selection_timeout_ms=config.mongodb_server_selection_timeout_ms,
        enabled=config.enable_database,
    )
    try:
        if not manager.ping():
            print("MongoDB is unavailable; administrator creation was not completed.")
            return 1
        full_name = input("Administrator full name: ").strip()
        email = input("Administrator email: ").strip()
        password = getpass.getpass("Administrator password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.")
            return 1
        user = AuthService(manager).create_initial_admin(full_name, email, password)
        print(f"Administrator account created for {user['email']}.")
        return 0
    except APIError as error:
        print(error.message)
        return 1
    except (OSError, PyMongoError, RuntimeError):
        print("MongoDB is unavailable; administrator creation was not completed.")
        return 1
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(main())
