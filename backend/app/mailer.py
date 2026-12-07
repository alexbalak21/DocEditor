import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from flask import current_app

from . import util


def send(to_address, to_name, subject, html, plain="", attachments=()):
    """attachments: iterable of (filename, bytes, mimetype)."""
    cfg = current_app.config
    driver = cfg["MAIL_DRIVER"]
    plain = plain or _strip(html)
    if driver == "log":
        util.info("mail.log_driver", to=to_address, subject=subject, body=plain[:500],
                  attachments=",".join(a[0] for a in attachments))
        return
    from .config import env, env_int
    from_addr = env("MAIL_FROM_ADDRESS")
    if not from_addr:
        raise RuntimeError("MAIL_FROM_ADDRESS must be configured.")
    msg = EmailMessage()
    msg["From"] = f'{env("MAIL_FROM_NAME", cfg["APP_NAME"])} <{from_addr}>'
    msg["To"] = f"{to_name} <{to_address}>" if to_name else to_address
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="doceditor")
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    for name, data, mime in attachments:
        main, _, sub = mime.partition("/")
        msg.add_attachment(data, maintype=main, subtype=sub or "octet-stream", filename=name)
    if driver != "smtp":
        raise RuntimeError(f"Unsupported mail driver: {driver}")
    host, port = env("MAIL_HOST", "localhost"), env_int("MAIL_PORT", 587)
    enc = env("MAIL_ENCRYPTION", "tls").lower()
    ctx = ssl.create_default_context()
    smtp = smtplib.SMTP_SSL(host, port, timeout=15, context=ctx) if enc == "ssl" else smtplib.SMTP(host, port, timeout=15)
    try:
        if enc == "tls":
            smtp.starttls(context=ctx)
        user, pw = env("MAIL_USERNAME"), env("MAIL_PASSWORD")
        if user and pw:
            smtp.login(user, pw)
        smtp.send_message(msg)
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    util.info("mail.sent", to=to_address, subject=subject)


def _strip(html):
    import re
    return re.sub(r"<[^>]+>", "", html)
