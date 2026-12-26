
from getpass import getpass

from app.core.security import hash_password
from app.repositories.user_repository import (
    users_collection,
    create_user,
    get_user_by_email,
)
from app.repositories.audit_repository import create_audit_log


def main():
    existing_admin = users_collection.find_one({"role": "ADMIN"})

    if existing_admin:
        print("An admin account already exists. Bootstrap refused.")
        return

    full_name = input("Admin full name: ").strip()
    email = input("Admin email: ").strip().lower()

    if len(full_name) < 2 or len(email) < 5:
        print("Invalid name or email.")
        return

    if get_user_by_email(email):
        print("This email is already registered.")
        return

    password = getpass("Admin password: ")
    confirm_password = getpass("Confirm password: ")

    if len(password) < 8 or len(password) > 128:
        print("Password must contain 8–128 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    user = create_user(
        full_name=full_name,
        email=email,
        hashed_password=hash_password(password),
        role="ADMIN",
    )

    if not user:
        print("Admin creation failed.")
        return

    user_id = str(user["_id"])

    create_audit_log(
        actor_id=user_id,
        action="ADMIN_BOOTSTRAPPED",
        entity_type="USER",
        entity_id=user_id,
        metadata={"role": "ADMIN"},
    )

    print("Admin account created successfully.")


if __name__ == "__main__":
    main()
