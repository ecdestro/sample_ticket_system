import argparse
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MARKER_RE = re.compile(r"^_# ([A-Z]{4}) #_$")
ALLOWED_CODES = {"HEAD", "TAGS", "STAT", "BODY"}
ALLOWED_STATUSES = {"open", "pending", "in-progress", "blocked", "resolved", "closed"}
MAX_HEAD_BYTES = 32
MAX_BODY_BYTES = 640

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

    head, truncated = truncate_utf8_bytes((sanitize_text(" ".join(sections["HEAD"]), allow_newlines=False).strip()), MAX_HEAD_BYTES)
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
            head TEXT NOT NULL CHECK (LENGTH(CAST(head AS BLOB)) <= 32),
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

def unique_archive_dest(archive_dir: Path, filename: str) -> Path:
    dest = archive_dir / filename
    if not dest.exists():
        return dest
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    counter = 1
    while True:
        candidate = archive_dir / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1

def ingest_tickets(incoming_dir: Path, archive_dir: Path, db_path: Path) -> tuple(int, int):
    archive_dir.mkdir(parents=True, exist_ok=True)
    conn = init_db(db_path)
    moved_files: list[tuple[Path, Path]] = []
    skipped_duplicates = 0

    try:
        with conn:
            for txt_path in sorted(incoming_dir.glob("*.txt")):
                if not txt_path.is_file():
                    continue
                rec = parse_ticket(txt_path)
                cur = conn.execute(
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
                if cur.rowcount > 0:
                    dest = unique_archive_dest(archive_dir, txt_path.name)
                    moved_files.append((txt_path, dest))
                else:
                    skipped_duplicates += 1
    finally:
        conn.close()
    
    for src, dest in moved_files:
        shutil.move(str(src), str(dest))

    return len(moved_files), skipped_duplicates

def search_tickets(
        db_path: Path,
        status: str | None = None,
        tag: str | None = None,
        query: str | None = None,
        limit: int = 20,
    ) -> list[tuple]:
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    clauses: list[str] = []
    params: list[object] = []

    if status:
        clauses.append("status = ?")
        params.append(status.strip().lower())

    if tag:
        # Space-padded match so "net" does not falsely match with "subnet"
        clauses.append("(' ' || tags || ' ') LIKE ?")
        params.append(f"% {tag.strip().lower()} %")

    if query:
        clauses.append("(head LIKE ? or body LIKE ?)")
        pattern = f"%{query.strip()}%"
        params.extend([pattern, pattern])

    sql = "SELECT id, status, tags, head, source_file FROM tickets"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()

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
    c_ing.add_argument("-a", "--archive", default="./tickets/archive")
    c_ing.add_argument("--db", default="./tickets/tickets.db")

    c_srch = sub.add_parser("search", help="Query tickets in SQLite")
    c_srch.add_argument("-s", "--status", choices=sorted(ALLOWED_STATUSES))
    c_srch.add_argument("-t", "--tag", help="Exact single tag match (e.g. malf or hardware)")
    c_srch.add_argument("-q", "--query", help="Substring search in HEAD or BODY")
    c_srch.add_argument("-n", "--limit", type=int, default=20, help="Max rows to show")
    c_srch.add_argument("--db", default="./tickets/tickets.db")

    args = parser.parse_args()
    if args.cmd == "new":
        created = create_ticket(Path(args.dir), args.title, args.tags, args.status)
        print(created)
    elif args.cmd == "ingest":
        imported, skipped = ingest_tickets(Path(args.dir), Path(args.archive), Path(args.db))
        print(f"Imported & archived {imported} | Skipped duplicates: {skipped}")
    elif args.cmd == "search":
        rows = search_tickets(
                Path(args.db),
                status=args.status,
                tag=args.tag,
                query=args.query,
                limit=args.limit,
            )

        if not rows:
            print("No matching tickets.")
        else:
            for tid, st, tg, hd, src in rows:
                print(f"[{tid}] ({st}) [{tg}] {hd} <{src}>")

if __name__ == "__main__":
    main()

