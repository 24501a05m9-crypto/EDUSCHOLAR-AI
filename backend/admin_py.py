
from getpass import getpass

from app.core.security import hash_password
from app.repositories.audit_repository import create_audit_log
from app.repositories.user_repository import create_user

name = input("Admin full name: ").strip()
email = input("Admin email: ").strip().lower()
password = getpass("Admin password: ")
confirm_password = getpass("Confirm password: ")

if password != confirm_password:
    print("Passwords do not match.")
elif len(password) < 8:
    print("Password must contain at least 8 characters.")
else:
    admin = create_user(
        full_name=name,
        email=email,
        hashed_password=hash_password(password),
        role="ADMIN",
    )

    if admin:
        create_audit_log(
            actor_id=str(admin["_id"]),
            action="ADMIN_REGISTERED",
            entity_type="USER",
            entity_id=str(admin["_id"]),
            metadata={"role": "ADMIN"},
        )
        print("ADMIN account created successfully!")
        print("Email:", admin["email"])
        print("Role:", admin["role"])
    else:
        print("This email is already registered.")
