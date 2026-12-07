"""Small SMTP service used by the ZONIX report dialog.

The service is deliberately independent from Qt so it can be tested without
opening a window.  No credentials are stored in the project database.
"""
import mimetypes
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(address):
    address=(address or "").strip()
    if len(address)>254 or not EMAIL_RE.fullmatch(address):
        raise ValueError("Электрондық пошта мекенжайын дұрыс енгізіңіз.")
    return address


def send_report(recipient, subject, body, attachment, host, port, sender, password, tls=True, timeout=12):
    recipient=validate_email(recipient)
    sender=validate_email(sender)
    host=(host or "").strip()
    if not host:
        raise ValueError("SMTP серверін енгізіңіз.")
    try:
        port=int(port)
    except (TypeError,ValueError) as error:
        raise ValueError("SMTP портын дұрыс енгізіңіз.") from error
    if not 1 <= port <= 65535:
        raise ValueError("SMTP порты 1–65535 аралығында болуы керек.")
    attachment=Path(attachment)
    if not attachment.is_file():
        raise ValueError("Есеп файлы табылмады.")
    message=EmailMessage()
    message["From"]=sender
    message["To"]=recipient
    message["Subject"]=(subject or "ZONIX есебі").strip()
    message.set_content(body or "ZONIX есебі тіркелді.")
    mime,_=mimetypes.guess_type(attachment.name)
    maintype,subtype=(mime or "application/octet-stream").split("/",1)
    message.add_attachment(attachment.read_bytes(),maintype=maintype,subtype=subtype,filename=attachment.name)
    try:
        with smtplib.SMTP(host,port,timeout=timeout) as smtp:
            smtp.ehlo()
            if tls:
                smtp.starttls()
                smtp.ehlo()
            smtp.login(sender,password or "")
            smtp.send_message(message)
    except (OSError,smtplib.SMTPException) as error:
        raise RuntimeError(f"Электрондық пошта жіберілмеді: {error}") from error
    return "Есеп электрондық поштаға жіберілді."
