# Package Delivery App (CSE 4701)

Flask + PostgreSQL app on top of `db/01_schema.sql` (your schema, unchanged).

## Run
1. `docker compose up -d`   (starts Postgres and runs db/01_schema.sql, 02_views.sql, 03_seed.sql)
2. `python -m venv venv && source venv/bin/activate`   (Windows: `venv\Scripts\activate`)
3. `pip install -r requirements.txt`
4. `python app.py` then open http://127.0.0.1:5000

To reset the database: `docker compose down -v && docker compose up -d`.
Without Docker: create a database `delivery`, run the three SQL files in order with psql, and set
`DATABASE_URL=postgresql://user:pass@localhost:5432/delivery`.

## Demo logins
- Customer IDs 1, 2 (individual) and 3 (contract, can bill to account)
- Staff password: `staff123` (set `STAFF_PASSWORD` to change)
- Tracking numbers 1001, 1002

## Features
- Register / log in (by customer ID), edit and delete account
- Ship a package (creates package + payment + optional customs declaration)
- Purchase history: your packages, payments, status, invoices
- Public package tracking by number
- Staff: view all packages, record tracking events (DB CHECKs enforce signedBy only on 'delivered')

## Notes
- The schema has no email/password columns, so login is by customer ID. To match the assignment's email
  account requirement, add `email` and `passwordHash` to `customer` and hash with werkzeug.security.
- IDs are MAX+1 under a table lock because the schema has no auto-increment.
