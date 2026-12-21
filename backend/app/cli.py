import getpass

import click

from . import crypto
from .extensions import db
from .util import statements


def register(app):
    @app.cli.command("init-db")
    def init_db():
        """Create all tables on an empty database (skip it if you reuse the PHP database)."""
        import os
        sql = open(os.path.join(app.config["ROOT"], "schema.sql"), encoding="utf-8").read()
        raw = db.engine.raw_connection()
        try:
            cur = raw.cursor()
            for stmt in statements(sql):
                cur.execute(stmt)
            raw.commit()
        finally:
            raw.close()
        click.echo("Tables created.")

    @app.cli.command("generate-key")
    def generate_key():
        """Print a new APP_KEY."""
        click.echo(crypto.generate_key())

    @app.cli.command("create-user")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", default=None)
    @click.option("--role", type=click.Choice(["admin", "user"]), default=None,
                  help="Default: admin for the very first account, user for every other one.")
    def create_user(name, email, password, role):
        """Create an account (there is no registration page)."""
        from .models import User
        from .services import accounts
        password = password or getpass.getpass("Password (min 10): ")
        accounts.validate_new_password(password)
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            raise click.ClickException("That email already exists.")
        role = role or ("user" if User.query.count() else "admin")
        db.session.add(User(name=name, email=email, role=role, password_hash=accounts.hash_password(password)))
        db.session.commit()
        click.echo(f"Account created with role: {role}.")

    @app.cli.command("set-role")
    @click.argument("email")
    @click.argument("role", type=click.Choice(["admin", "user"]))
    def set_role(email, role):
        """Change an account's role. The last administrator cannot be demoted."""
        from .models import User
        u = User.query.filter_by(email=email.strip().lower()).first()
        if not u:
            raise click.ClickException("No such account.")
        if role == "user" and u.role == "admin" and User.query.filter_by(role="admin").count() <= 1:
            raise click.ClickException("That is the last administrator; promote someone else first.")
        u.role = role
        u.auth_version = (u.auth_version or 1) + 1      # signs the account out so the new role applies cleanly
        db.session.commit()
        click.echo(f"{u.email} is now {role}.")

    @app.cli.command("reset-password")
    @click.argument("email")
    @click.option("--password", default=None)
    def reset_password(email, password):
        """Set a new password for an account from the command line (e.g. the only administrator is locked out)."""
        from .models import AuthDevice, User
        from .services import accounts
        u = User.query.filter_by(email=email.strip().lower()).first()
        if not u:
            raise click.ClickException("No such account.")
        password = password or getpass.getpass("New password (min 10): ")
        accounts.validate_new_password(password)
        u.password_hash = accounts.hash_password(password)
        u.auth_version += 1
        AuthDevice.query.filter_by(user_id=u.id).delete()
        db.session.commit()
        click.echo("Password changed; all sessions ended.")

    @app.cli.command("reset-totp")
    @click.argument("email")
    def reset_totp(email):
        """Turn off two-step verification for a user (lost phone AND recovery codes)."""
        from .models import TotpRecoveryCode, User
        u = User.query.filter_by(email=email.strip().lower()).first()
        if not u:
            raise click.ClickException("No such user.")
        u.totp_secret = u.totp_enabled_at = u.totp_last_step = None
        TotpRecoveryCode.query.filter_by(user_id=u.id).delete()
        u.auth_version += 1
        db.session.commit()
        click.echo("Two-step verification turned off; all sessions ended.")
