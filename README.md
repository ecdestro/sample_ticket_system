# sample_ticket_system
A sample of a bare-bones ticketing system in SQLite via Python

New ticket ex:
```
python tickets.py new "Ticket title here" -t "space_delimited_tags" -s open -d ./tickets/incoming
```
will create a time-stamped txt file in ./tickets/incoming/ that can be edited in any plaintext editor

Ingest existing tickets for db ex:
```
python tickets.py -d ./tickets/incoming --db ./tickets/tickets.db
```
will take the tickets from the incoming directory and apply them to ./tickets/tickets.db

Search for tickets in the db file (./tickets/tickets.db by default) ex:
```
python tickets.py search -s open -t "printer" -q "toner" -n 5
```
will look for open tickets with the printer tag that ask for toner and return up to 5 rows
