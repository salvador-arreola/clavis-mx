"""Create the local accounts. Runs against emulators only."""
import os

import firebase_admin
from firebase_admin import auth

assert os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"), "Emulators only"
firebase_admin.initialize_app()

for email, name in [
    ("owner@example.com", "Negocio"),
    ("jurado@example.com", "Jurado"),
    ("nuevo@example.com", "Cuenta nueva"),
]:
    try:
        auth.create_user(email=email, password="clavis1234", display_name=name, email_verified=True)
        print("created", email)
    except auth.EmailAlreadyExistsError:
        print("already exists", email)
