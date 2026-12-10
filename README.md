# tickets.py

Lightweight plain-text ticket creation and ingestion backed by SQLite. New tickets are written as timestamped `.txt` files for fast capture, then parsed into a SQLite database and moved to an archive directory.

## Synopsis

```bash
tickets.py new [-t TAGS] [-s STATUS] [-d DIR] title
tickets.py ingest [-d DIR] [-a ARCHIVE_DIR] [--db DB_PATH]
tickets.py search [-s STATUS] [-t TAG] [-q QUERY] [-n LIMIT] [--db DB_PATH]
