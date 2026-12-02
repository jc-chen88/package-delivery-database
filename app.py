import os
from contextlib import contextmanager
from decimal import Decimal
from functools import wraps

import psycopg2
import psycopg2.errors
import psycopg2.extras
from flask import Flask, flash, redirect, render_template, request, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")
STAFF_PASSWORD = os.environ.get("STAFF_PASSWORD", "staff123")
DB_URL = os.environ.get("DATABASE_URL", "postgresql://app:app@localhost:5432/delivery")


@contextmanager
def cursor():
    """One transaction per block: commits on success, rolls back on error."""
    conn = psycopg2.connect(DB_URL)
    try:
        with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
    finally:
        conn.close()


def next_id(cur, table, col):
    # Schema has no auto-increment, so take MAX+1 under a table lock.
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
        if not session.get("staff"):
            flash("Staff login required.")
            return redirect("/staff")
        return f(*a, **k)
    return wrapper


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/login")
def login():
    try:
        cid = int(request.form["customer_id"])
    except ValueError:
        cid = -1
    with cursor() as cur:
        cur.execute("SELECT 1 FROM customer WHERE customerID=%s", (cid,))
        ok = cur.fetchone()
    if ok:
        session.clear()
        session["customer_id"] = cid
        return redirect("/dashboard")
    flash("Unknown customer ID.")
    return redirect("/")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        with cursor() as cur:
            cid = next_id(cur, "customer", "customerID")
            cur.execute("INSERT INTO customer (customerID,name,address,phone) VALUES (%s,%s,%s,%s)",
                        (cid, f["name"], f["address"], f["phone"]))
            if f.get("contract"):
                acct = next_id(cur, "contract_customer", "accountNumber")
                cur.execute("INSERT INTO contract_customer (customerID,accountNumber) VALUES (%s,%s)", (cid, acct))
        session.clear()
        session["customer_id"] = cid
        flash(f"Account created. Your customer ID is {cid}. Use it to log in.")
        return redirect("/dashboard")
    return render_template("register.html")


@app.route("/account", methods=["GET", "POST"])
@customer_required
def account():
    cid = session["customer_id"]
    with cursor() as cur:
        if request.method == "POST":
            f = request.form
            cur.execute("UPDATE customer SET name=%s,address=%s,phone=%s WHERE customerID=%s",
                        (f["name"], f["address"], f["phone"], cid))
            flash("Account updated.")
        cur.execute("""SELECT c.*, cc.accountNumber FROM customer c
                       LEFT JOIN contract_customer cc ON cc.customerID=c.customerID
                       WHERE c.customerID=%s""", (cid,))
        c = cur.fetchone()
    return render_template("account.html", c=c)


@app.post("/account/delete")
@customer_required
def delete_account():
    try:
        with cursor() as cur:
            cur.execute("DELETE FROM customer WHERE customerID=%s", (session["customer_id"],))
    except psycopg2.errors.ForeignKeyViolation:
        flash("Can't delete an account that still has packages or invoices on record.")
        return redirect("/account")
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
                   (SELECT eventType FROM tracking_event e WHERE e.trackingNumber=p.trackingNumber
                    ORDER BY eventTime DESC LIMIT 1) AS status
            FROM package p
            JOIN service s ON s.serviceID=p.serviceID
            LEFT JOIN payment pay ON pay.trackingNumber=p.trackingNumber
            WHERE p.customerID=%s ORDER BY p.trackingNumber DESC""", (cid,))
        packages = cur.fetchall()
        cur.execute("SELECT * FROM invoice WHERE customerID=%s ORDER BY billingMonth DESC", (cid,))
        invoices = cur.fetchall()
    return render_template("dashboard.html", packages=packages, invoices=invoices)


@app.route("/ship", methods=["GET", "POST"])
@customer_required
def ship():
    cid = session["customer_id"]
    with cursor() as cur:
        cur.execute("SELECT * FROM service ORDER BY baseRate DESC")
        services = cur.fetchall()
        cur.execute("SELECT 1 FROM contract_customer WHERE customerID=%s", (cid,))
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
            cur.execute("SELECT baseRate FROM service WHERE serviceID=%s", (f["service"],))
            amount = cur.fetchone()["baserate"] + weight * Decimal("0.50") + (Decimal("25") if haz == "Y" else 0)
            tn = next_id(cur, "package", "trackingNumber")
            cur.execute("""INSERT INTO package (trackingNumber,packageType,weight,hazardous,customerID,serviceID)
                           VALUES (%s,%s,%s,%s,%s,%s)""", (tn, f["ptype"], weight, haz, cid, f["service"]))
            cur.execute("""INSERT INTO payment (trackingNumber,amount,paymentMethod,cardNumber)
                           VALUES (%s,%s,%s,%s)""",
                        (tn, amount, method, f["card"] if method == "credit card" else None))
            if f.get("contents"):
                cur.execute("INSERT INTO customs_declaration VALUES (%s,%s,%s)",
                            (tn, f["contents"], f.get("value") or 0))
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
                       JOIN service s ON s.serviceID=p.serviceID WHERE p.trackingNumber=%s""", (n,))
        p = cur.fetchone()
        events = []
        if p:
            cur.execute("""SELECT e.*, ln.place FROM tracking_event e
                           JOIN location_name ln ON ln.locationID=e.locationID
                           WHERE e.trackingNumber=%s ORDER BY e.eventTime""", (n,))
            events = cur.fetchall()
    return render_template("track.html", p=p, events=events, n=n)


@app.route("/staff", methods=["GET", "POST"])
def staff():
    if request.method == "POST":
        if request.form.get("password") == STAFF_PASSWORD:
            session["staff"] = True
        else:
            flash("Wrong password.")
        return redirect("/staff")
    if not session.get("staff"):
        return render_template("staff.html", packages=None, locations=None)
    with cursor() as cur:
        cur.execute("""SELECT p.trackingNumber, c.name AS customer, s.name AS service,
                   (SELECT eventType FROM tracking_event e WHERE e.trackingNumber=p.trackingNumber
                    ORDER BY eventTime DESC LIMIT 1) AS status
                   FROM package p JOIN customer c ON c.customerID=p.customerID
                   JOIN service s ON s.serviceID=p.serviceID ORDER BY p.trackingNumber DESC""")
        packages = cur.fetchall()
        cur.execute("SELECT * FROM location_name ORDER BY locationID")
        locations = cur.fetchall()
    return render_template("staff.html", packages=packages, locations=locations)


@app.post("/staff/event")
@staff_required
def add_event():
    f = request.form
    etype = f["event_type"]
    signed = (f.get("signed_by") or None) if etype == "delivered" else None
    try:
        with cursor() as cur:
            cur.execute("""INSERT INTO tracking_event (trackingNumber,eventTime,eventType,signedBy,locationID)
                           VALUES (%s,now(),%s,%s,%s)""", (f["tracking"], etype, signed, f["location"]))
        flash("Event recorded.")
    except psycopg2.Error as e:
        flash(f"Could not add event: {(e.pgerror or str(e)).splitlines()[0]}")
    return redirect("/staff")


if __name__ == "__main__":
    app.run(debug=True)
