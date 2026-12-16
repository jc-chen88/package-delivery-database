# Package Delivery Database Application (CSE 4701)

Web app for a package delivery company, built with Flask and PostgreSQL.

## Run
1. Start Docker Desktop, then run `docker compose up -d`.
   On first start the database loads the SQL files in `db/` in this order:
   `01_schema.sql`, `02_accounts.sql`, `03_logic.sql`, `04_seed.sql`.
2. `python -m venv venv`, activate it, then `pip install -r requirements.txt`
3. `python app.py` and open http://127.0.0.1:5000

To reset the database after changing any SQL file:
`docker compose down -v` then `docker compose up -d`.

Docker must be running every time you use the app, or pages that use the database will fail with "connection refused."

## Demo logins (password `password123`)
| Account | Role |
|---|---|
| alice@example.com, bob@example.com | Customer |
| acme@example.com | Contract customer (can bill to account) |
| sam@example.com | Warehouse staff (log in at /staff) |

Demo tracking numbers: 1001, 1002.

## Features
**Public**
- Track a package by tracking number, with a timeline of events and locations

**Customers**
- Register with email and password (customer ID assigned), log in and out
- Edit or delete the account (deletion is blocked if packages or invoices exist)
- Ship a package: automatic pricing, payment by credit card, prepaid, or account (contract customers only), optional customs declaration
- Purchase history with status and amount paid, plus invoices for contract customers

**Warehouse staff**
- Separate employee login tied to one warehouse
- Warehouse stock page with a capacity bar
- Update package type and weight, mark packages as departed, record tracking events
- Search packages by customer name, service, status, minimum weight, and hazardous only
- Reports: revenue by service, top customers by spend, average delivery time by service, warehouse utilization, contract customers with more than $100 invoiced

**Database**
- Trigger `trg_capacity` rejects an arrival at a full warehouse
- Views `location_name` and `warehouse_stock`
- Passwords hashed with bcrypt through pgcrypto
- CHECK and foreign key constraints from the schema

## Mapping to the project requirements
| Requirement | Where |
|---|---|
| Register an account with an email and get an ID | /register |
| Modify or delete the account | /account |
| Check purchase history | /dashboard |
| Employees log in and check or update stock | /staff |
| Capacity check before new items arrive | trigger in `db/03_logic.sql`, error shown in the app |

## Watching the database while using the app (demo)
To print every SQL statement as it runs, add this line under `db:` in `docker-compose.yml`:
```
command: postgres -c log_statement=all
```
Then run `docker compose up -d` and, in a second terminal:
```
docker compose logs -f --tail 20 db
```
To inspect tables directly:
```
docker compose exec db psql -U app -d delivery
```

## Project layout
```
app.py              Flask routes and queries
db/                 SQL scripts (schema, accounts, views/trigger, seed data)
templates/          HTML pages
static/style.css    Styles
docker-compose.yml  PostgreSQL container
```

## Notes
- New customer IDs and tracking numbers are assigned as the current maximum plus one under a table lock, because the schema uses plain integer keys.
- Account-billed payments are not yet linked to invoices, and there is no invoice generation page.