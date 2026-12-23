"""A stand-in for Alaro Compare on the loopback address, which keeps what each request sent and answers as the test
sets."""

from __future__ import annotations

import io
import json
import threading
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

REDLINE_PDF = b"%PDF-1.7 the redline"
TRACKED_CHANGES = b"PK the tracked changes"
CHANGES: dict[str, Any] = {
    "_type": "document",
    "content": [
        {
            "_type": "section",
            "content": [
                {
                    "_type": "paragraph",
                    "content": [
                        {"text": "The buyer pays the price in "},
                        {"_type": "change", "number": 1, "type": "deletion", "content": [{"text": "May"}]},
                        {"_type": "change", "number": 2, "type": "insertion", "content": [{"text": "June"}]},
                        {"text": "."},
                    ],
                }
            ],
        }
    ],
}
_SHUTDOWN_POLL_SECONDS = 0.05


def zip_answer(members: dict[str, bytes] | None = None) -> bytes:
    held = (
        members
        if members is not None
        else {
            "redline.pdf": REDLINE_PDF,
            "redline.docx": TRACKED_CHANGES,
            "changes.json": json.dumps(CHANGES).encode(),
        }
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in held.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def refusal(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> Answer:
    content = json.dumps({"code": code, "message": message}).encode()
    return Answer(status=status, media_type="application/json", content=content, headers=headers or {})


@dataclass
class Answer:
    status: int = 200
    media_type: str = "application/zip"
    content: bytes = field(default_factory=zip_answer)
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Sent:
    path: str
    user_agent: str
    fields: dict[str, str]
    files: dict[str, tuple[str, bytes]]


class StandInService:
    def __init__(self) -> None:
        self.answer = Answer()
        self.sent: list[Sent] = []
        self.url = ""


class _Server(ThreadingHTTPServer):
    def __init__(self, service: StandInService) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.service = service


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        server = self.server
        if not isinstance(server, _Server):
            raise TypeError("The handler serves only the stand-in's own server")
        body = self.rfile.read(int(self.headers["Content-Length"]))
        server.service.sent.append(_sent(self.path, self.headers["User-Agent"], self.headers["Content-Type"], body))
        answer = server.service.answer
        self.send_response(answer.status)
        self.send_header("Content-Type", answer.media_type)
        self.send_header("Content-Length", str(len(answer.content)))
        for name, value in answer.headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(answer.content)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Logs nothing, so standard error holds only what the code under test writes."""


def _sent(path: str, user_agent: str, content_type: str, body: bytes) -> Sent:
    form = BytesParser(EmailMessage, policy=HTTP).parsebytes(f"Content-Type: {content_type}\r\n\r\n".encode() + body)
    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for part in form.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not isinstance(name, str):
            raise ValueError("A part of the form has no name")
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):
            raise ValueError(f"The part {name} holds no bytes")
        filename = part.get_filename()
        if filename is None:
            fields[name] = payload.decode()
        else:
            files[name] = (filename, payload)
    return Sent(path=path, user_agent=user_agent, fields=fields, files=files)


@contextmanager
def standing_in() -> Iterator[StandInService]:
    service = StandInService()
    server = _Server(service)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": _SHUTDOWN_POLL_SECONDS})
    thread.start()
    try:
        service.url = f"http://127.0.0.1:{server.server_address[1]}"
        yield service
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
