"""Keep pinned data but mask personal data and secrets inside it (--scrub-pin-data).

- Email addresses become email-1@example.com, email-2@example.com, ... The same address
  always gets the same number within one workflow, so joins and duplicates still show.
  Addresses already at example.com / .org / .net are kept.
- Phone numbers become PHONE-1, PHONE-2, ... Two shapes are treated as phone numbers:
  any value under a phone-like key (phone, mobile, tel, whatsapp, fax, msisdn) with 7 to 15
  digits, and international numbers written with a leading + inside any text.
  Plain digit strings elsewhere (ids, amounts, dates) are left alone.
- Known token shapes, Bearer tokens, `secret=...` assignments and values under secret-like
  keys (password, token, apiKey, ...) become the placeholder, as in the secrets step. In pinned
  data also any key ending in token / secret / key / hash / password / signature / salt / nonce
  (sessionKey, cart_token, passwordHash, ...) when its value is one random-looking word.
Keys, structure, numbers and all other text stay as they are.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable

from . import secrets as S

EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
SAFE_DOMAINS = ("@example.com", "@example.org", "@example.net")
PHONE_KEY = re.compile(r"(?:^|[-_ .])(?:phone|phones|mobile|cell|tel|telephone|whatsapp|fax|msisdn)(?:$|[-_ .]|number|no)", re.I)
PHONE_KEY_CAMEL = re.compile(r"(?:phone|mobile|whatsapp|msisdn|telephone)", re.I)
# key names that end in a secret-ish word: sessionKey, cart_token, messageSecret, passwordHash, postman-token ...
SECRETISH_KEY = re.compile(r"(?i:(?:^|[-_ .])(?:token|secret|key|hash|password|passwd|signature|salt|nonce))$"
                           r"|(?<=[a-z0-9])(?:Token|Secret|Key|Hash|Password|Signature|Salt|Nonce)$")
INTL_PHONE = re.compile(r"(?<![\w+])\+\d[\d ().-]{6,20}\d(?!\d)")


def _digits(text: str) -> int:
    return sum(c.isdigit() for c in text)


def _random_looking(value: str) -> bool:
    """One word of 8+ characters that mixes letters and digits (or is long), not an expression or placeholder."""
    v = value.strip()
    if len(v) < 8 or any(c.isspace() for c in v) or not S.plausible_secret(v):
        return False
    has_digit, has_alpha = any(c.isdigit() for c in v), any(c.isalpha() for c in v)
    return (has_digit and has_alpha) or len(v) >= 24


def _phone_key(key: str) -> bool:
    return bool(PHONE_KEY.search(key) or PHONE_KEY_CAMEL.search(key))


class _Scrubber:
    def __init__(self, placeholder: str, redact_text: Callable[[str, str], tuple[str, list[str]]]):
        self.placeholder = placeholder
        self.redact_text = redact_text
        self.emails: dict[str, str] = {}
        self.phones: dict[str, str] = {}
        self.counts: Counter = Counter()

    def email(self, m: re.Match) -> str:
        addr = m.group(0)
        if addr.lower().endswith(SAFE_DOMAINS):
            return addr
        key = addr.lower()
        if key not in self.emails:
            self.emails[key] = f"email-{len(self.emails) + 1}@example.com"
        self.counts["email"] += 1
        return self.emails[key]

    def phone(self, raw: str) -> str:
        key = re.sub(r"\D", "", raw)
        if key not in self.phones:
            self.phones[key] = f"PHONE-{len(self.phones) + 1}"
        self.counts["phone number"] += 1
        return self.phones[key]

    def text(self, value: str) -> str:
        out, kinds = self.redact_text(value, self.placeholder)
        if kinds:
            self.counts["secret"] += len(kinds)
        out = EMAIL.sub(self.email, out)

        def intl(m: re.Match) -> str:
            frag = m.group(0)
            return self.phone(frag) if 8 <= _digits(frag) <= 15 else frag

        return INTL_PHONE.sub(intl, out)

    def walk(self, value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: self.walk(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [self.walk(v, key) for v in value]
        if isinstance(value, bool) or value is None:
            return value
        if key and _phone_key(key) and isinstance(value, (str, int)) and 7 <= _digits(str(value)) <= 15:
            return self.phone(str(value))
        if isinstance(value, str):
            if key and self.placeholder not in value and (
                    (key.lower().replace("-", "_") in S.DIRECT_NAMES | {"api_key", "refresh_token", "private_key"} and S.plausible_secret(value))
                    or (SECRETISH_KEY.search(key) and _random_looking(value))):
                self.counts["secret"] += 1
                return self.placeholder
            return self.text(value)
        return value


def scrub(pin: Any, placeholder: str, redact_text: Callable[[str, str], tuple[str, list[str]]]) -> tuple[Any, Counter]:
    """Return (masked copy of pinData, counts per kind)."""
    s = _Scrubber(placeholder, redact_text)
    return s.walk(pin), s.counts
