# sample_ticket_system
A sample of a bare-bones ticketing system in SQLite via Python

New ticket ex:
```
python tickets.py new "Ticket title here" -t "space_delimited_tags" -s open -d ./incoming
```
will create a time-stamped txt file in ./incoming/ that can be edited in any plaintext editor

Ingest existing tickets for db ex:
```
python tickets.py -d ./incoming --db ./tickets.db
```
will take the tickets from the incoming directory and apply them to ./tickets.db
