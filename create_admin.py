
from getpass import getpass

from werkzeug.security import generate_password_hash
from backend.supabase_client import get_supabase


def create_admin():
    supabase = get_supabase()

    print("\n--- BookLens Admin Account Setup ---")

    username = input("Enter admin username: ").strip()

    if not username:
        print("Username cannot be empty.")
        return

    password = getpass("Enter admin password: ")
    confirm_password = getpass("Confirm admin password: ")

    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    existing = (
        supabase.table("users")
        .select("id")
        .eq("username", username)
        .execute()
    )

    if existing.data:
        print("This username already exists.")
        return

    password_hash = generate_password_hash(password)

    result = (
        supabase.table("users")
        .insert({
            "username": username,
            "password_hash": password_hash,
            "role": "admin"
        })
        .execute()
    )

    if result.data:
        print(f"\nAdmin account '{username}' created successfully!")
    else:
        print("Admin account creation failed.")


if __name__ == "__main__":
    create_admin()
