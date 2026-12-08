import argparse
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MARKER_RE = re.compile(r"^_# ([A-Z]{4}) #_$")
ALLOWED_CODES = {"HEAD", "TAGS", "STAT", "BODY"}
ALLOWED_STATUSES = {"open", "pending", "in-progress", "blocked", "resolved", "closed"}
MAX_BODY_BYTES = 512

def sanitize_text(text: str, allow_newlines: bool = True) -> str:
    cleaned = []
    for ch in text:
        code = ord(ch)
        if ch == "\n" and allow_newlines:
            cleaned.append(ch)
        elif ch == "\t":
            cleaned.append(" ")
        elif code < 32 or code  == 127:
            continue
        else:
            cleaned.append(ch)        
    return "".join(cleaned)

def truncate_utf8_bytes(text: str, max_bytes: int) -> tuple[str, bool]:
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text, False
    truncated = raw[:max_bytes].decode("utf-8", errors="ignore")
    return truncated, True

def create_ticket(out_dir: Path, title: str, tags: str = "", status: str = "open") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).astimezone()
    stamp = now.strftime("%Y-%m-%d_%H%M%S")
    slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in title.strip().lower()).strip("-")
    path = out_dir / f"{stamp}_{slug[:32]}.txt" if slug else out_dir / f"{stamp}.txt"

    content = (
            f"_# HEAD #_\n"
            f"{sanitize_text(title.strip(), allow_newlines=False)}\n"
            f"_# TAGS #_\n"
            f"{sanitize_text(tags.strip(), allow_newlines=False)}\n"
            f"_# STAT #_\n"
            f"{status}\n"
            f"_# BODY #_\n"
    )
    path.write_text(content, encoding="utf-8")
    return path

def parse_ticket(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    sections: dict[str, list[str]] = {"HEAD": [], "TAGS": [], "STAT": [], "BODY": []}
    bad_codes: list[str] = []
    current_code: str | None = None

    for line in lines:
        m = MARKER_RE.match(line.strip())
        if m:
            code = m.group(1)
            if code in ALLOWED_CODES:
                current_code = code
            else:
                current_code = None
                bad_codes.append(code)
            continue

        if current_code is not None:
            sections[current_code].append(line)

    tags: list[str] = []
    for tok in sanitize_text(" ".join(sections["TAGS"]), allow_newlines=False).lower().split():
        if tok not in tags:
            tags.append(tok)

    head = sanitize_text(" ".join(sections["HEAD"]), allow_newlines=False).strip()
    status = sanitize_text(" ".join(sections["STAT"]), allow_newlines=False).strip().lower()
    raw_body = sanitize_text(" ".join(sections["BODY"]), allow_newlines=True).strip()
    body, was_truncated = truncate_utf8_bytes(raw_body, MAX_BODY_BYTES)

    is_malformed = False
    if bad_codes or not head or status not in ALLOWED_STATUSES:
        is_malformed = True
    if is_malformed and "malf" not in tags:
        tags.append("malf")

    return {
            "source_file": path.name,
            "head": head or "(untitled)",
            "tags": " ".join(tags),
            "status": status if status in ALLOWED_STATUSES else "open",
            "body": body,
            "truncated": was_truncated,
            "bad_codes": bad_codes,
    }

def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT NOT NULL UNIQUE,
            head TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            body TEXT NOT NULL CHECK (LENGTH(CAST(body AS BLOB)) <= 512),
            truncated INTEGER NOT NULL DEFAULT 0,
            imported_ad TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    return conn

def main() -> None:
    parser = argparse.ArgumentParser(description="Create or ingest _# XXXX #_ tickets.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    c_new = sub.add_parser("new", help="Create a new ticket file")
    c_new.add_argument("title")
    c_new.add_argument("-t", "--tags", default="")
    c_new.add_argument("-s", "--status", default="open", choices=sorted(ALLOWED_STATUSES))
    c_new.add_argument("-d", "--dir", default="./tickets/incoming")

    c_ing = sub.add_parser("ingest", help="Parse .txt tickets into SQLite")
    c_ing.add_argument("-d", "--dir", default="./tickets/incoming")
    c_ing.add_argument("--db", default="./tickets.db")

    args = parser.parse_args()
    if args.cmd == "new":
        created = create_ticket(Path(args.dir), args.title, args.tags, args.status)
        print(created)
    elif args.cmd == "ingest":
        conn = init_db(Path(args.db))
        with conn:
            for txt_path in sorted(Path(args.dir).glob("*.txt")):
                rec = parse_ticket(txt_path)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO tickets (source_file, head, tags, status, body, truncated)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec["source_file"],
                        rec["head"],
                        rec["tags"],
                        rec["status"],
                        rec["body"],
                        1 if rec["truncated"] else 0,
                    ),
                )
        conn.close()

if __name__ == "__main__":
    main()

