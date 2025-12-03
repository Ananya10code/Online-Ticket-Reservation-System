from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

DB = 'database.db'

app = Flask(__name__)
app.secret_key = 'replace-with-a-secure-random-key'

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    # Users
    cur.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        is_admin INTEGER DEFAULT 0
    )''')
    # Schedules
    cur.execute('''
    CREATE TABLE IF NOT EXISTS schedules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        source TEXT NOT NULL,
        destination TEXT NOT NULL,
        date TEXT NOT NULL,
        time TEXT NOT NULL,
        price REAL NOT NULL,
        total_seats INTEGER NOT NULL
    )''')
    # Seats / bookings
    cur.execute('''
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        schedule_id INTEGER,
        seat_number INTEGER,
        status TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(schedule_id) REFERENCES schedules(id)
    )''')
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT is_admin FROM users WHERE id=?", (session['user_id'],))
        row = cur.fetchone()
        conn.close()
        if not row or row['is_admin'] != 1:
            flash('Admin access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def index():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM schedules ORDER BY date, time LIMIT 10")
    schedules = cur.fetchall()
    conn.close()
    return render_template('index.html', schedules=schedules)

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)", (name,email,password))
            conn.commit()
            flash('Registration successful. Please login.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash('Error: ' + str(e), 'danger')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cur.fetchone()
        conn.close()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['is_admin'] = user['is_admin']
            flash('Logged in successfully.', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/search', methods=['GET','POST'])
def search():
    schedules = []
    if request.method == 'POST':
        src = request.form['source']
        dst = request.form['destination']
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM schedules WHERE source LIKE ? AND destination LIKE ? ORDER BY date,time", (f'%{src}%','%'+dst+'%'))
        schedules = cur.fetchall()
        conn.close()
    return render_template('search.html', schedules=schedules)

@app.route('/schedule/<int:schedule_id>')
def schedule_detail(schedule_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM schedules WHERE id=?", (schedule_id,))
    schedule = cur.fetchone()
    # find booked seats
    cur.execute("SELECT seat_number FROM bookings WHERE schedule_id=? AND status='CONFIRMED'", (schedule_id,))
    booked = [r['seat_number'] for r in cur.fetchall()]
    conn.close()
    return render_template('schedule.html', schedule=schedule, booked=booked)

@app.route('/book/<int:schedule_id>', methods=['POST'])
@login_required
def book(schedule_id):
    seat = int(request.form['seat'])
    conn = get_db()
    cur = conn.cursor()
    # check if already booked
    cur.execute("SELECT * FROM bookings WHERE schedule_id=? AND seat_number=? AND status='CONFIRMED'", (schedule_id, seat))
    if cur.fetchone():
        flash('Seat already booked. Choose another seat.', 'danger')
        conn.close()
        return redirect(url_for('schedule_detail', schedule_id=schedule_id))
    # simulate payment success
    cur.execute("INSERT INTO bookings (user_id, schedule_id, seat_number, status) VALUES (?,?,?,?)", (session['user_id'], schedule_id, seat, 'CONFIRMED'))
    conn.commit()
    conn.close()
    flash(f'Seat {seat} booked successfully!', 'success')
    return redirect(url_for('my_bookings'))

@app.route('/my_bookings')
@login_required
def my_bookings():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""SELECT b.id as booking_id, s.title, s.source, s.destination, s.date, s.time, b.seat_number, s.price
                   FROM bookings b JOIN schedules s ON b.schedule_id = s.id
                   WHERE b.user_id=?""", (session['user_id'],))
    bookings = cur.fetchall()
    conn.close()
    return render_template('my_bookings.html', bookings=bookings)

@app.route('/cancel/<int:booking_id>')
@login_required
def cancel(booking_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE bookings SET status='CANCELLED' WHERE id=? AND user_id=?", (booking_id, session['user_id']))
    conn.commit()
    conn.close()
    flash('Booking cancelled.', 'info')
    return redirect(url_for('my_bookings'))

# Admin routes
@app.route('/admin')
@admin_required
def admin_panel():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM schedules ORDER BY date,time")
    schedules = cur.fetchall()
    conn.close()
    return render_template('admin.html', schedules=schedules)

@app.route('/admin/add', methods=['GET','POST'])
@admin_required
def add_schedule():
    if request.method == 'POST':
        title = request.form['title']
        source = request.form['source']
        destination = request.form['destination']
        date = request.form['date']
        time = request.form['time']
        price = float(request.form['price'])
        total_seats = int(request.form['total_seats'])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO schedules (title,source,destination,date,time,price,total_seats) VALUES (?,?,?,?,?,?,?)",
                    (title,source,destination,date,time,price,total_seats))
        conn.commit()
        conn.close()
        flash('Schedule added.', 'success')
        return redirect(url_for('admin_panel'))
    return render_template('add_schedule.html')

if __name__ == '__main__':
    init_db()
    # create a default admin if not exists
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email='admin@example.com'")
    if not cur.fetchone():
        cur.execute("INSERT INTO users (name,email,password,is_admin) VALUES (?,?,?,1)", 
                    ('Admin','admin@example.com', generate_password_hash('admin123')))
        conn.commit()
    conn.close()
    app.run(host='0.0.0.0', port=5000, debug=True)
