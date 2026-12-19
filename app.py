
from flask import Flask, render_template, request, redirect, url_for, session
from database import create_tables, get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
import sqlite3
import qrcode
import os

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "local-demo-secret-change-this"
)

# Recognize HTTPS requests forwarded by Render
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)


@app.route('/')
def home():
    return render_template('index.html')



@app.route('/student-login', methods=['GET', 'POST'])
def student_login():

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()

        student = conn.execute(
            "SELECT * FROM students WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if student and check_password_hash(student['password'], password):
            session.clear()
            session['student_id'] = student['id']

            return render_template(
                'student_dashboard.html',
                student_name=student['full_name']
            )

        return render_template(
            'student_login.html',
            error="Invalid email or password!"
        )

    return render_template('student_login.html')



@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        password = request.form['password']
        usn = request.form['usn']

        hashed_password = generate_password_hash(password)
        conn = get_db_connection()

        try:
            conn.execute("""
                INSERT INTO students
                (full_name, email, password, usn)
                VALUES (?, ?, ?, ?)
            """, (full_name, email, hashed_password, usn))

            conn.commit()

        except sqlite3.IntegrityError:
            return "Email or USN already registered!"

        finally:
            conn.close()

        return redirect(url_for('student_login'))

    return render_template('register.html')


# Generate QR Code
@app.route('/generate-qr')
def generate_qr():

    if 'student_id' not in session:
        return redirect(url_for('student_login'))

    complaint_url = request.url_root.rstrip('/') + url_for(
        'submit_complaint'
    )

    qr = qrcode.make(complaint_url)

    qr_folder = os.path.join('static', 'qr')
    os.makedirs(qr_folder, exist_ok=True)

    qr.save(os.path.join(qr_folder, 'complaint_qr.png'))

    return redirect(url_for('static', filename='qr/complaint_qr.png'))


# Submit Complaint
@app.route('/submit-complaint', methods=['GET', 'POST'])
def submit_complaint():

    if 'student_id' not in session:
        return redirect(url_for('student_login'))

    if request.method == 'POST':
        category = request.form['category']
        title = request.form['title']
        description = request.form['description']

        conn = get_db_connection()

        try:
            conn.execute("""
                INSERT INTO complaints
                (student_id, category, title, description)
                VALUES (?, ?, ?, ?)
            """, (
                session['student_id'],
                category,
                title,
                description
            ))

            conn.commit()

            message = "Complaint submitted successfully!"
            message_color = "green"

        except sqlite3.Error:
            message = "Complaint could not be submitted!"
            message_color = "red"

        finally:
            conn.close()

        return render_template(
            'submit_complaint.html',
            message=message,
            message_color=message_color
        )

    return render_template('submit_complaint.html')


# View My Complaints
@app.route('/my-complaints')
def my_complaints():

    if 'student_id' not in session:
        return redirect(url_for('student_login'))

    conn = get_db_connection()

    complaints = conn.execute(
        """SELECT * FROM complaints
        WHERE student_id = ?
        ORDER BY created_at DESC""",
        (session['student_id'],)
    ).fetchall()

    conn.close()

    return render_template(
        'my_complaints.html',
        complaints=complaints
    )


# Admin Login

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()

        admin = conn.execute(
            "SELECT * FROM admins WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if admin and check_password_hash(admin['password'], password):
            session.clear()
            session['admin_id'] = admin['id']

            return redirect(url_for('admin_dashboard'))

        return render_template(
            'admin_login.html',
            error="Invalid Admin Email or Password!"
        )

    return render_template('admin_login.html')


# Admin Dashboard
@app.route('/admin-dashboard')
def admin_dashboard():

    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))

    conn = get_db_connection()

    total_complaints = conn.execute(
        "SELECT COUNT(*) FROM complaints"
    ).fetchone()[0]

    pending_complaints = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'Pending'"
    ).fetchone()[0]

    in_progress_complaints = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'In Progress'"
    ).fetchone()[0]

    resolved_complaints = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'"
    ).fetchone()[0]

    status = request.args.get('status', 'All')

    if status == 'All':
        complaints = conn.execute("""
            SELECT complaints.*, students.full_name
            FROM complaints
            JOIN students ON complaints.student_id = students.id
            ORDER BY complaints.created_at DESC
        """).fetchall()

    elif status in ['Pending', 'In Progress', 'Resolved']:
        complaints = conn.execute("""
            SELECT complaints.*, students.full_name
            FROM complaints
            JOIN students ON complaints.student_id = students.id
            WHERE complaints.status = ?
            ORDER BY complaints.created_at DESC
        """, (status,)).fetchall()

    else:
        status = 'All'

        complaints = conn.execute("""
            SELECT complaints.*, students.full_name
            FROM complaints
            JOIN students ON complaints.student_id = students.id
            ORDER BY complaints.created_at DESC
        """).fetchall()

    conn.close()

    return render_template(
        'admin_dashboard.html',
        complaints=complaints,
        selected_status=status,
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        in_progress_complaints=in_progress_complaints,
        resolved_complaints=resolved_complaints
    )


# Logout
@app.route('/logout')
def logout():

    session.clear()

    return redirect(url_for('student_login'))


# Create Demo Admin Account
def create_admin_account():

    conn = get_db_connection()

    admin = conn.execute(
        "SELECT * FROM admins WHERE email = ?",
        ("admin@example.com",)
    ).fetchone()

    if admin is None:
        hashed_password = generate_password_hash("AdminDemo123!")

        conn.execute("""
            INSERT INTO admins (email, password)
            VALUES (?, ?)
        """, ("admin@example.com", hashed_password))

        conn.commit()

    conn.close()


# Update Complaint Status
@app.route('/update-complaint-status/<int:complaint_id>', methods=['POST'])
def update_complaint_status(complaint_id):

    if 'admin_id' not in session:
        return redirect(url_for('admin_login'))

    status = request.form.get('status')

    allowed_statuses = ['Pending', 'In Progress', 'Resolved']

    if status not in allowed_statuses:
        return "Invalid status", 400

    conn = get_db_connection()

    conn.execute(
        "UPDATE complaints SET status = ? WHERE id = ?",
        (status, complaint_id)
    )

    conn.commit()
    conn.close()

    return redirect(url_for('admin_dashboard'))


# Initialize database and demo admin for local and online hosting
create_tables()
create_admin_account()


if __name__ == '__main__':
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1"
    )
