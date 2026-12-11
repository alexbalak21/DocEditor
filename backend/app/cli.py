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

    @app.cli.command("seed-demo")
    def seed_demo():
        """Wipe documents/customers/items/notes and load the fictional demo data (DEMO_MODE=1)."""
        from . import demo
        if not app.config.get("DEMO_MODE"):
            raise click.ClickException("Set DEMO_MODE=1 first (this command deletes data).")
        demo.seed()
        click.echo("Demo data loaded.")

    @app.cli.command("generate-key")
    def generate_key():
        """Print a new APP_KEY."""
        click.echo(crypto.generate_key())

    @app.cli.command("create-user")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", default=None)
    def create_user(name, email, password):
        """Create a user (there is no registration page)."""
        from .models import User
        from .services import accounts
        password = password or getpass.getpass("Password (min 10): ")
        accounts.validate_new_password(password)
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            raise click.ClickException("That email already exists.")
        db.session.add(User(name=name, email=email, password_hash=accounts.hash_password(password)))
        db.session.commit()
        click.echo("User created.")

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
