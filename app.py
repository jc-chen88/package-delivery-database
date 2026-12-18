import os
from contextlib import contextmanager
from decimal import Decimal
from functools import wraps

import oracledb
from flask import Flask, flash, redirect, render_template, request, session

# NUMBER(x,2) columns come back as Decimal instead of float (needed for the price math in /ship)
oracledb.defaults.fetch_decimals = True

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

DB_USER = os.environ.get("DB_USER", "system")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "change_me")
DB_DSN = os.environ.get("DB_DSN", "localhost:1521/FREEPDB1")

# Same hash expression used by the sample data script (unsalted SHA-256, uppercase hex)
HASH = "RAWTOHEX(STANDARD_HASH(:{n}, 'SHA256'))"


class DictCursor:
    """Wraps an Oracle cursor so rows come back as dicts with lowercase keys
    (like psycopg2's RealDictCursor), so the templates keep working."""

    def __init__(self, cur):
        self.cur = cur

    def execute(self, sql, params=None):
        self.cur.execute(sql, params if params is not None else [])
        if self.cur.description:
            cols = [d[0].lower() for d in self.cur.description]
            self.cur.rowfactory = lambda *args: dict(zip(cols, args))
        return self

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    @property
    def description(self):
        return self.cur.description


@contextmanager
def cursor():
    conn = oracledb.connect(user=DB_USER, password=DB_PASSWORD, dsn=DB_DSN)
    try:
        raw = conn.cursor()
        try:
            yield DictCursor(raw)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            raw.close()
    finally:
        conn.close()


def ora_code(e):
    """Oracle error number from an oracledb exception (1 for ORA-00001, etc.)."""
    err = e.args[0] if e.args else None
    return getattr(err, "code", None)


def ora_message(e):
    """First line of the Oracle error, without the 'ORA-xxxxx: ' prefix."""
    err = e.args[0] if e.args else None
    msg = getattr(err, "message", None) or str(e)
    first = msg.splitlines()[0]
    return first.split(": ", 1)[-1]


def next_id(cur, table, col):
    cur.execute(f"LOCK TABLE {table} IN EXCLUSIVE MODE")
    cur.execute(f"SELECT COALESCE(MAX({col}),0)+1 AS n FROM {table}")
    return cur.fetchone()["n"]


def customer_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if "customer_id" not in session:
            flash("Please log in first.")
            return redirect("/")
        return f(*a, **k)
    return wrapper


def staff_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if not session.get("employee_id"):
            flash("Staff login required.")
            return redirect("/staff")
        return f(*a, **k)
    return wrapper


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/login")
def login():
    f = request.form
    with cursor() as cur:
        cur.execute(f"""SELECT customerID FROM customer
                        WHERE LOWER(email)=LOWER(:1) AND passwordHash = {HASH.format(n=2)}""",
                    (f["email"], f["password"]))
        u = cur.fetchone()
    if u:
        session.clear()
        session["customer_id"] = u["customerid"]
        return redirect("/dashboard")
    flash("Wrong email or password.")
    return redirect("/")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            with cursor() as cur:
                cid = next_id(cur, "customer", "customerID")
                cur.execute(f"""INSERT INTO customer (customerID,name,address,phone,email,passwordHash)
                                VALUES (:1,:2,:3,:4,:5,{HASH.format(n=6)})""",
                            (cid, f["name"], f["address"], f["phone"], f["email"], f["password"]))
                if f.get("contract"):
                    acct = next_id(cur, "contract_customer", "accountNumber")
                    cur.execute("INSERT INTO contract_customer (customerID,accountNumber) VALUES (:1,:2)",
                                (cid, acct))
        except oracledb.IntegrityError as e:
            if ora_code(e) == 1:  # ORA-00001 unique constraint (email)
                flash("That email is already registered.")
                return redirect("/register")
            raise
        session.clear()
        session["customer_id"] = cid
        flash(f"Account created. Your customer ID is {cid}.")
        return redirect("/dashboard")
    return render_template("register.html")


@app.route("/account", methods=["GET", "POST"])
@customer_required
def account():
    cid = session["customer_id"]
    if request.method == "POST":
        f = request.form
        try:
            with cursor() as cur:
                cur.execute("UPDATE customer SET name=:1,email=:2,address=:3,phone=:4 WHERE customerID=:5",
                            (f["name"], f["email"], f["address"], f["phone"], cid))
                if f.get("password"):
                    cur.execute(f"UPDATE customer SET passwordHash={HASH.format(n=1)} WHERE customerID=:2",
                                (f["password"], cid))
            flash("Account updated.")
        except oracledb.IntegrityError as e:
            if ora_code(e) == 1:
                flash("That email is used by another account.")
            else:
                raise
    with cursor() as cur:
        cur.execute("""SELECT c.*, cc.accountNumber FROM customer c
                       LEFT JOIN contract_customer cc ON cc.customerID=c.customerID
                       WHERE c.customerID=:1""", (cid,))
        c = cur.fetchone()
    return render_template("account.html", c=c)


@app.post("/account/delete")
@customer_required
def delete_account():
    try:
        with cursor() as cur:
            cur.execute("DELETE FROM customer WHERE customerID=:1", (session["customer_id"],))
    except oracledb.IntegrityError as e:
        if ora_code(e) == 2292:  # ORA-02292 child record found
            flash("Can't delete an account that still has packages or invoices on record.")
            return redirect("/account")
        raise
    session.clear()
    flash("Account deleted.")
    return redirect("/")


@app.route("/dashboard")
@customer_required
def dashboard():
    cid = session["customer_id"]
    with cursor() as cur:
        cur.execute("""
            SELECT p.trackingNumber, p.packageType, p.weight, s.name AS service, pay.amount,
                   (SELECT e.eventType FROM tracking_event e WHERE e.trackingNumber=p.trackingNumber
                    ORDER BY e.eventTime DESC FETCH FIRST 1 ROW ONLY) AS status
            FROM package p
            JOIN service s ON s.serviceID=p.serviceID
            LEFT JOIN payment pay ON pay.trackingNumber=p.trackingNumber
            WHERE p.customerID=:1 ORDER BY p.trackingNumber DESC""", (cid,))
        packages = cur.fetchall()
        cur.execute("SELECT * FROM invoice WHERE customerID=:1 ORDER BY billingMonth DESC", (cid,))
        invoices = cur.fetchall()
    return render_template("dashboard.html", packages=packages, invoices=invoices)


@app.route("/ship", methods=["GET", "POST"])
@customer_required
def ship():
    cid = session["customer_id"]
    with cursor() as cur:
        cur.execute("SELECT * FROM service ORDER BY baseRate DESC")
        services = cur.fetchall()
        cur.execute("SELECT 1 FROM contract_customer WHERE customerID=:1", (cid,))
        contract = bool(cur.fetchone())
        if request.method == "POST":
            f = request.form
            method = f["method"]
            if method == "account" and not contract:
                flash("Only contract customers can bill to an account.")
                return redirect("/ship")
            if method == "credit card" and not f.get("card"):
                flash("Enter a card number.")
                return redirect("/ship")
            weight = Decimal(f["weight"])
            haz = "Y" if f.get("hazardous") else "N"
            cur.execute("SELECT baseRate FROM service WHERE serviceID=:1", (int(f["service"]),))
            amount = cur.fetchone()["baserate"] + weight * Decimal("0.50") + (Decimal("25") if haz == "Y" else 0)
            tn = next_id(cur, "package", "trackingNumber")
            cur.execute("""INSERT INTO package (trackingNumber,packageType,weight,hazardous,customerID,serviceID)
                           VALUES (:1,:2,:3,:4,:5,:6)""",
                        (tn, f["ptype"], weight, haz, cid, int(f["service"])))
            cur.execute("""INSERT INTO payment (trackingNumber,amount,paymentMethod,cardNumber)
                           VALUES (:1,:2,:3,:4)""",
                        (tn, amount, method, f["card"] if method == "credit card" else None))
            if f.get("contents"):
                cur.execute("INSERT INTO customs_declaration VALUES (:1,:2,:3)",
                            (tn, f["contents"], Decimal(f.get("value") or 0)))
            flash(f"Package created. Tracking number {tn}, total ${amount:.2f}.")
            return redirect(f"/track/{tn}")
    return render_template("ship.html", services=services, contract=contract)


@app.route("/track")
def track_form():
    n = request.args.get("n", "")
    return redirect(f"/track/{n}") if n.isdigit() else redirect("/")


@app.route("/track/<int:n>")
def track(n):
    with cursor() as cur:
        cur.execute("""SELECT p.*, s.name AS service, s.deliverySpeed FROM package p
                       JOIN service s ON s.serviceID=p.serviceID WHERE p.trackingNumber=:1""", (n,))
        p = cur.fetchone()
        events = []
        if p:
            cur.execute("""SELECT e.*, lnm.place FROM tracking_event e
                           JOIN location_name lnm ON lnm.locationID=e.locationID
                           WHERE e.trackingNumber=:1 ORDER BY e.eventTime""", (n,))
            events = cur.fetchall()
    return render_template("track.html", p=p, events=events, n=n)


@app.route("/staff", methods=["GET", "POST"])
def staff():
    if request.method == "POST":
        f = request.form
        with cursor() as cur:
            cur.execute(f"""SELECT employeeID, locationID FROM employee
                            WHERE LOWER(email)=LOWER(:1) AND passwordHash = {HASH.format(n=2)}""",
                        (f["email"], f["password"]))
            u = cur.fetchone()
        if u:
            session.clear()
            session["employee_id"], session["location_id"] = u["employeeid"], u["locationid"]
        else:
            flash("Wrong email or password.")
        return redirect("/staff")
    if not session.get("employee_id"):
        return render_template("staff.html", stock=None)
    loc = session["location_id"]
    with cursor() as cur:
        cur.execute("""SELECT w.address, w.maxPackages, (SELECT COUNT(*) FROM warehouse_stock s
                       WHERE s.locationID=w.locationID) AS used FROM warehouse w WHERE w.locationID=:1""", (loc,))
        wh = cur.fetchone()
        cur.execute("""SELECT p.trackingNumber, p.packageType, p.weight, p.hazardous, c.name AS customer, s.name AS service
                       FROM warehouse_stock ws JOIN package p ON p.trackingNumber=ws.trackingNumber
                       JOIN customer c ON c.customerID=p.customerID JOIN service s ON s.serviceID=p.serviceID
                       WHERE ws.locationID=:1 ORDER BY p.trackingNumber""", (loc,))
        stock = cur.fetchall()
        cur.execute("SELECT * FROM location_name ORDER BY locationID")
        locations = cur.fetchall()
    return render_template("staff.html", wh=wh, stock=stock, locations=locations, loc=loc)


@app.post("/staff/event")
@staff_required
def add_event():
    f = request.form
    etype = f["event_type"]
    signed = (f.get("signed_by") or None) if etype == "delivered" else None
    try:
        with cursor() as cur:
            cur.execute("""INSERT INTO tracking_event (trackingNumber,eventTime,eventType,signedBy,locationID)
                           VALUES (:1,LOCALTIMESTAMP,:2,:3,:4)""",
                        (int(f["tracking"]), etype, signed, int(f["location"])))
        flash("Event recorded.")
    except oracledb.Error as e:
        # includes the capacity trigger's ORA-20001 "Warehouse is full" message
        flash("Could not add event: " + ora_message(e))
    except ValueError:
        flash("Could not add event: tracking number and location must be numbers.")
    return redirect("/staff")


@app.post("/staff/package")
@staff_required
def update_package():
    f = request.form
    with cursor() as cur:
        cur.execute("UPDATE package SET packageType=:1, weight=:2 WHERE trackingNumber=:3",
                    (f["ptype"], Decimal(f["weight"]), int(f["tracking"])))
    flash("Package updated.")
    return redirect("/staff")


REPORTS = [
    ("Revenue by service", """
        SELECT s.name AS service, COUNT(*) AS packages, SUM(pay.amount) AS revenue
        FROM package p
        JOIN service s ON s.serviceID = p.serviceID
        JOIN payment pay ON pay.trackingNumber = p.trackingNumber
        GROUP BY s.name ORDER BY revenue DESC"""),
    ("Top customers by spend", """
        SELECT c.name AS customer, COUNT(*) AS packages, SUM(pay.amount) AS total_spent
        FROM customer c
        JOIN package p ON p.customerID = c.customerID
        JOIN payment pay ON pay.trackingNumber = p.trackingNumber
        GROUP BY c.customerID, c.name ORDER BY total_spent DESC
        FETCH FIRST 5 ROWS ONLY"""),
    ("Average delivery time by service (hours, pickup to delivered)", """
        SELECT s.name AS service, COUNT(*) AS delivered_packages,
               ROUND(AVG((CAST(d.eventTime AS DATE) - CAST(pk.eventTime AS DATE)) * 24), 1) AS avg_hours
        FROM package p
        JOIN service s ON s.serviceID = p.serviceID
        JOIN tracking_event pk ON pk.trackingNumber = p.trackingNumber AND pk.eventType = 'pickup'
        JOIN tracking_event d  ON d.trackingNumber = p.trackingNumber AND d.eventType = 'delivered'
        GROUP BY s.name ORDER BY avg_hours"""),
    ("Warehouse utilization", """
        SELECT w.address, w.maxPackages AS capacity, COUNT(ws.trackingNumber) AS in_stock,
               ROUND(100.0 * COUNT(ws.trackingNumber) / w.maxPackages, 0) AS percent_full
        FROM warehouse w
        LEFT JOIN warehouse_stock ws ON ws.locationID = w.locationID
        GROUP BY w.locationID, w.address, w.maxPackages"""),
    ("Contract customers with more than $100 invoiced", """
        SELECT c.name, cc.accountNumber, COUNT(*) AS invoices, SUM(i.amountDue) AS total_invoiced
        FROM contract_customer cc
        JOIN customer c ON c.customerID = cc.customerID
        JOIN invoice i ON i.customerID = cc.customerID
        GROUP BY c.name, cc.accountNumber
        HAVING SUM(i.amountDue) > 100"""),
]


@app.route("/staff/reports")
@staff_required
def reports():
    out = []
    with cursor() as cur:
        for title, sql in REPORTS:
            cur.execute(sql)
            out.append((title, [d[0].lower() for d in cur.description], cur.fetchall()))
    return render_template("reports.html", reports=out)


@app.route("/staff/search")
@staff_required
def search():
    a = request.args
    where, params = ["1=1"], {}
    if a.get("customer"):
        where.append("LOWER(c.name) LIKE LOWER(:b_customer)")
        params["b_customer"] = "%" + a["customer"] + "%"
    if a.get("service"):
        where.append("p.serviceID = :b_service")
        params["b_service"] = int(a["service"])
    if a.get("status"):
        where.append("COALESCE(st.eventType, 'none') = :b_status")
        params["b_status"] = a["status"]
    if a.get("min_weight"):
        where.append("p.weight >= :b_min_weight")
        params["b_min_weight"] = Decimal(a["min_weight"])
    if a.get("hazardous"):
        where.append("p.hazardous = 'Y'")
    sql = """
        SELECT p.trackingNumber, p.packageType, p.weight, p.hazardous, c.name AS customer,
               s.name AS service, COALESCE(st.eventType, 'none') AS status, pay.amount
        FROM package p
        JOIN customer c ON c.customerID = p.customerID
        JOIN service s ON s.serviceID = p.serviceID
        LEFT JOIN payment pay ON pay.trackingNumber = p.trackingNumber
        OUTER APPLY (SELECT e.eventType FROM tracking_event e
                     WHERE e.trackingNumber = p.trackingNumber
                     ORDER BY e.eventTime DESC FETCH FIRST 1 ROW ONLY) st
        WHERE """ + " AND ".join(where) + " ORDER BY p.trackingNumber"
    with cursor() as cur:
        cur.execute("SELECT serviceID, name FROM service ORDER BY name")
        services = cur.fetchall()
        cur.execute(sql, params)
        rows = cur.fetchall()
    return render_template("search.html", rows=rows, services=services)


if __name__ == "__main__":
    app.run(debug=True)