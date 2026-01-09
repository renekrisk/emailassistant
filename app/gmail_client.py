from __future__ import annotations

import base64
import email.utils
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from bs4 import BeautifulSoup
from googleapiclient.discovery import build


@dataclass
class Attachment:
    filename: str
    path: str
    mime_type: str


@dataclass
class EmailMessage:
    message_id: str
    subject: str
    sender: str
    date: str
    snippet: str
    body: str
    attachments: List[Attachment]


def build_gmail_service(creds):
    return build("gmail", "v1", credentials=creds)


def _decode_base64(data: str) -> str:
    return base64.urlsafe_b64decode(data.encode("utf-8")).decode("utf-8", errors="replace")


def _extract_text_from_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text("\n")


def _get_header(headers, name: str) -> str:
    for header in headers:
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def _parse_date(value: str) -> str:
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed:
            return parsed.isoformat()
    except Exception:
        pass
    return value


def _walk_parts(parts, text_parts, attachments):
    for part in parts:
        mime_type = part.get("mimeType", "")
        filename = part.get("filename", "")
        body = part.get("body", {})
        data = body.get("data")
        attachment_id = body.get("attachmentId")
        if mime_type.startswith("text/plain") and data:
            text_parts.append(_decode_base64(data))
        elif mime_type.startswith("text/html") and data:
            text_parts.append(_extract_text_from_html(_decode_base64(data)))
        elif filename and attachment_id:
            attachments.append((filename, attachment_id, mime_type))
        if "parts" in part:
            _walk_parts(part["parts"], text_parts, attachments)


def _download_attachment(service, user_id: str, message_id: str, attachment_id: str, filename: str, target_dir: str) -> Optional[str]:
    try:
        attachment = service.users().messages().attachments().get(
            userId=user_id, messageId=message_id, id=attachment_id
        ).execute()
        data = attachment.get("data")
        if not data:
            return None
        file_bytes = base64.urlsafe_b64decode(data.encode("utf-8"))
        safe_name = filename.replace(os.sep, "_")
        os.makedirs(target_dir, exist_ok=True)
        path = os.path.join(target_dir, f"{message_id}_{safe_name}")
        with open(path, "wb") as file_handle:
            file_handle.write(file_bytes)
        return path
    except Exception:
        return None


def fetch_recent_emails(service, window_hours: int, attachment_dir: str, user_id: str = "me") -> List[EmailMessage]:
    now = datetime.now(timezone.utc)
    after_ts = int((now - timedelta(hours=window_hours)).timestamp())
    query = f"after:{after_ts}"

    result = service.users().messages().list(userId=user_id, q=query, labelIds=["INBOX"]).execute()
    messages = result.get("messages", [])

    emails: List[EmailMessage] = []
    for msg in messages:
        full = service.users().messages().get(userId=user_id, id=msg["id"], format="full").execute()
        payload = full.get("payload", {})
        headers = payload.get("headers", [])

        subject = _get_header(headers, "Subject") or "(no subject)"
        sender = _get_header(headers, "From")
        date = _parse_date(_get_header(headers, "Date"))
        snippet = full.get("snippet", "")

        text_parts: List[str] = []
        attachment_meta: List[tuple] = []
        if "parts" in payload:
            _walk_parts(payload["parts"], text_parts, attachment_meta)
        else:
            body = payload.get("body", {})
            data = body.get("data")
            if data:
                text_parts.append(_decode_base64(data))

        attachments: List[Attachment] = []
        for filename, attachment_id, mime_type in attachment_meta:
            path = _download_attachment(service, user_id, msg["id"], attachment_id, filename, attachment_dir)
            if path:
                attachments.append(Attachment(filename=filename, path=path, mime_type=mime_type))

        body = "\n".join(part.strip() for part in text_parts if part.strip())
        emails.append(
            EmailMessage(
                message_id=msg["id"],
                subject=subject,
                sender=sender,
                date=date,
                snippet=snippet,
                body=body,
                attachments=attachments,
            )
        )

    return emails


def cleanup_old_attachments(directory: str, max_age_days: int = 7) -> None:
    """Removes files from the specified directory that are older than max_age_days."""
    if not os.path.exists(directory):
        return

    current_time = time.time()
    max_age_seconds = max_age_days * 24 * 60 * 60

    for filename in os.listdir(directory):
        file_path = os.path.join(directory, filename)
        if os.path.isfile(file_path):
            file_age = current_time - os.path.getmtime(file_path)
            if file_age > max_age_seconds:
                try:
                    os.remove(file_path)
                except Exception:
                    pass
