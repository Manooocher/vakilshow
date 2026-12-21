"""The offline copy of open cases (AC-28; docs/runbooks/continuity.md): one HTML file that a
browser opens without the internet. The table is encrypted with AES-256-GCM under a key
derived from OFFLINE_COPY_PASSWORD (PBKDF2-SHA256); the page decrypts it with WebCrypto.
Nothing readable is in the file without the password."""

import base64
import functools
import hashlib
import hmac
import json
import os
from collections.abc import Sequence
from datetime import datetime

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.bot.form_screens import STATUS_LABELS
from app.persian import jalali_datetime
from app.services.privacy import OfflineRow
from app.texts import fa

ITERATIONS = 600_000  # OWASP 2023 guidance for PBKDF2-HMAC-SHA256
SALT_BYTES = 16
NONCE_BYTES = 12
FORMAT = 1


def _table(rows: Sequence[OfflineRow]) -> list[list[str]]:
    return [
        [
            row.code,
            row.service,
            STATUS_LABELS[row.status],
            jalali_datetime(row.submitted_at),
            jalali_datetime(row.updated_at),
            row.lawyer or "",
            row.phone or "",
        ]
        for row in rows
    ]


DIGEST_SALT = b"offline-copy-digest-v1"


@functools.lru_cache(maxsize=4)
def _digest_key(password: str) -> bytes:
    # As slow as the page's own key: a database copy holds the fingerprint and enough to
    # rebuild the table, so a fast HMAC would let it test passwords faster than the file does.
    return hashlib.pbkdf2_hmac("sha256", password.encode(), DIGEST_SALT, ITERATIONS, dklen=32)


def digest(rows: Sequence[OfflineRow], password: str) -> str:
    """Fingerprint of the content, to tell whether the list changed. Keyed, so the stored
    value says nothing about the phone numbers in it."""
    canonical = json.dumps(_table(rows), ensure_ascii=False, separators=(",", ":"))
    return hmac.new(_digest_key(password), canonical.encode(), hashlib.sha256).hexdigest()


def _key(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS, dklen=32)


def encrypt(plain: bytes, password: str) -> dict[str, str | int]:
    salt, nonce = os.urandom(SALT_BYTES), os.urandom(NONCE_BYTES)
    sealed = AESGCM(_key(password, salt)).encrypt(nonce, plain, None)
    return {
        "v": FORMAT,
        "iter": ITERATIONS,
        "salt": base64.b64encode(salt).decode(),
        "iv": base64.b64encode(nonce).decode(),
        "data": base64.b64encode(sealed).decode(),
    }


def decrypt(payload: dict[str, str | int], password: str) -> bytes:
    """The same operation as the page's script; for tests and for the runbook check."""
    salt = base64.b64decode(str(payload["salt"]))
    nonce = base64.b64decode(str(payload["iv"]))
    return AESGCM(_key(password, salt)).decrypt(nonce, base64.b64decode(str(payload["data"])), None)


def _json_for_script(value: object) -> str:
    # Inside <script>: "</" would end the element early.
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


SCRIPT = """
const PAYLOAD = __PAYLOAD__;
const TEXTS = __TEXTS__;
function fromBase64(text) {
  return Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
}
async function openCopy(password) {
  const base = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey(
    {name: "PBKDF2", salt: fromBase64(PAYLOAD.salt), iterations: PAYLOAD.iter, hash: "SHA-256"},
    base, {name: "AES-GCM", length: 256}, false, ["decrypt"]);
  const plain = await crypto.subtle.decrypt(
    {name: "AES-GCM", iv: fromBase64(PAYLOAD.iv)}, key, fromBase64(PAYLOAD.data));
  return JSON.parse(new TextDecoder().decode(plain));
}
function render(copy) {
  const out = document.getElementById("out");
  out.replaceChildren();
  const when = document.createElement("p");
  when.textContent = copy.generated;
  out.appendChild(when);
  if (copy.rows.length === 0) {
    const empty = document.createElement("p");
    empty.textContent = TEXTS.empty;
    out.appendChild(empty);
    return;
  }
  const table = document.createElement("table");
  const head = table.insertRow();
  for (const name of copy.columns) {
    const cell = document.createElement("th");
    cell.textContent = name;
    head.appendChild(cell);
  }
  for (const row of copy.rows) {
    const line = table.insertRow();
    for (const value of row) {
      line.insertCell().textContent = value;
    }
  }
  out.appendChild(table);
}
if (typeof document !== "undefined") {
  document.getElementById("form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.getElementById("message");
    message.textContent = "";
    if (!globalThis.crypto || !crypto.subtle) {
      message.textContent = TEXTS.noCrypto;
      return;
    }
    try {
      render(await openCopy(document.getElementById("password").value));
      document.getElementById("form").hidden = true;
    } catch (error) {
      message.textContent = TEXTS.wrong;
    }
  });
}
"""

PAGE = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>__TITLE__</title>
<style>
body { font-family: Tahoma, sans-serif; margin: 1.5rem; line-height: 1.8; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #999; padding: 0.3rem 0.5rem; text-align: right; }
th { background: #eee; }
td:first-child { font-family: monospace; direction: ltr; text-align: left; }
#message { color: #a00; }
</style>
</head>
<body>
<h1>__TITLE__</h1>
<form id="form">
<label for="password">__PROMPT__</label><br>
<input id="password" type="password" autocomplete="off" autofocus>
<button type="submit">__OPEN__</button>
<p id="message" role="alert"></p>
</form>
<div id="out"></div>
<script>__SCRIPT__</script>
</body>
</html>
"""


def render(rows: Sequence[OfflineRow], password: str, now: datetime) -> bytes:
    content = {
        "generated": fa.OFFLINE_HTML_GENERATED.format(date=jalali_datetime(now)),
        "columns": [
            fa.OFFLINE_COL_CODE,
            fa.OFFLINE_COL_SERVICE,
            fa.OFFLINE_COL_STATUS,
            fa.OFFLINE_COL_SUBMITTED,
            fa.OFFLINE_COL_CHANGED,
            fa.OFFLINE_COL_LAWYER,
            fa.OFFLINE_COL_PHONE,
        ],
        "rows": _table(rows),
    }
    payload = encrypt(json.dumps(content, ensure_ascii=False).encode(), password)
    texts = {
        "wrong": fa.OFFLINE_HTML_WRONG,
        "noCrypto": fa.OFFLINE_HTML_NO_CRYPTO,
        "empty": fa.OFFLINE_HTML_EMPTY,
    }
    script = SCRIPT.replace("__PAYLOAD__", _json_for_script(payload)).replace(
        "__TEXTS__", _json_for_script(texts)
    )
    page = (
        PAGE.replace("__TITLE__", fa.OFFLINE_HTML_TITLE)
        .replace("__PROMPT__", fa.OFFLINE_HTML_PROMPT)
        .replace("__OPEN__", fa.OFFLINE_HTML_OPEN)
        .replace("__SCRIPT__", script)
    )
    return page.encode()


def payload_of(page: bytes) -> dict[str, str | int]:
    """Read the encrypted payload back out of a page (tests, runbook check)."""
    text = page.decode()
    start = text.index("const PAYLOAD = ") + len("const PAYLOAD = ")
    end = text.index(";\n", start)
    loaded: dict[str, str | int] = json.loads(text[start:end])
    return loaded


def filename(now: datetime) -> str:
    return f"open-cases-{now:%Y%m%d-%H%M}.html"
