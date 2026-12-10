# NAME

tickets - create, ingest, and search plain-text support tickets backed
by SQLite

# SYNOPSIS

**tickets.py new** \[**-t** tags**\]** \[**-s** status**\]** \[**-d**
dir**\]** *title*

**tickets.py ingest** \[**-d** dir**\]** \[**-a** archive_dir**\]**
\[**--db** db_path**\]**

**tickets.py search** \[**-s** status**\]** \[**-t** tag**\]** \[**-q**
query**\]** \[**-n** limit**\]** \[**--db** db_path**\]**

# DESCRIPTION

**tickets.py** provides a lightweight plain-text ticket workflow paired
with a SQLite database for indexing and querying. New tickets are
written as timestamped text files so issues can be logged quickly
without heavy setup, then ingested into SQLite and moved to an archive
directory.

# FILE FORMAT

Each ticket file uses four-letter section markers on their own lines:

**\_# HEAD \#\_**  
Short summary line for the ticket.

**\_# TAGS \#\_**  
Space-delimited lowercase tags. If parsing detects invalid section
markers, a missing heading, or an invalid status, the tag **malf** is
appended automatically.

**\_# STAT \#\_**  
Ticket status. Supported values are *open*, *pending*, *in-progress*,
*blocked*, *resolved*, and *closed*.

**\_# BODY \#\_**  
Multi-line ticket description and notes. Control characters other than
newlines and tabs are stripped during ingestion.

# LIMITS

During ingestion, text fields are sanitized and bounded by UTF-8 byte
length so multi-byte characters are not split mid-sequence:

- **HEAD** is capped at 32 UTF-8 bytes.

- **BODY** is capped at 640 UTF-8 bytes.

# COMMANDS

**new**  
Creates a timestamped *.txt* ticket file in *dir* (default:
*./tickets/incoming*).

**ingest**  
Initializes the SQLite database if needed, parses *.txt* files from
*dir* (default: *./tickets/incoming*), inserts new records by unique
filename, and moves newly imported files into *archive_dir* (default:
*./tickets/archive*) after the transaction commits.

**search**  
Queries the SQLite database for matching tickets ordered by descending
ID. Tag matching checks whole space-delimited tokens.

# FILES

*./tickets/incoming/\*.txt*  
Unprocessed plain-text ticket files.

*./tickets/archive/\*.txt*  
Processed ticket files moved after successful database insertion.

*./tickets/tickets.db*  
SQLite database storing ingested ticket rows.

# EXAMPLES

Create an open ticket and ingest pending files:

> tickets.py new "VPN drops on campus Wi-Fi" -t "vpn wifi" -s open
>     tickets.py ingest
>     tickets.py search -t malf

# SEE ALSO

**sqlite3**(1)
