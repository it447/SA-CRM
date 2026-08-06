"""Transactional email via Resend (https://resend.com) - used to send new-user
invite emails. This is a separate concern from the Cold Email Sequencer's
Gmail-OAuth sending: that's outbound cold email through a connected mailbox,
this is a handful of one-off system emails (invites), which is exactly what a
transactional provider is for.

Requires RESEND_API_KEY and a verified sending domain (RESEND_FROM_EMAIL).
If RESEND_API_KEY isn't set, sends are skipped with a clear log line rather
than failing the request that triggered them - inviting a user should still
work locally/without email configured, the admin just has to relay the invite
link manually.
"""
import os

import requests

RESEND_API_URL = "https://api.resend.com/emails"


def send_email(to, subject, html):
    api_key = os.environ.get("RESEND_API_KEY")
    if not api_key:
        print(f"[email_sender] RESEND_API_KEY not set - skipping email to {to}: {subject}")
        return False
    from_addr = os.environ.get("RESEND_FROM_EMAIL", "Scale Army CRM <onboarding@resend.dev>")
    resp = requests.post(
        RESEND_API_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": from_addr, "to": [to], "subject": subject, "html": html},
        timeout=10,
    )
    if resp.status_code >= 300:
        print(f"[email_sender] Resend error {resp.status_code}: {resp.text}")
        return False
    return True


def send_invite_email(name, email, invite_link):
    html = f"""
      <p>Hi {name},</p>
      <p>You've been invited to Scale Army CRM. Click below to set your password and log in:</p>
      <p><a href="{invite_link}">{invite_link}</a></p>
      <p>This link expires in 7 days.</p>
    """
    return send_email(email, "You're invited to Scale Army CRM", html)
