"""Common decoding for email subjects, addresses and attachment names."""

from email.header import decode_header


def decode_mime(value):
    if not value:
        return ""
    output = []
    for part, encoding in decode_header(value):
        if isinstance(part, bytes):
            output.append(part.decode(encoding or "utf-8", errors="replace"))
        else:
            output.append(str(part))
    return "".join(output)


def normalize_text(value):
    value = value or ""
    return (value.replace("\u200c", "").replace("\u200f", "")
            .replace("ي", "ی").replace("ك", "ک").replace("\xa0", " ")
            .strip())
