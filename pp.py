from flask import Flask, request, session, redirect, url_for, render_template, flash, g
from flask_mail import Mail, Message
import sqlite3
import re
import os
import sys
import io
import random
import time
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps


# ========== إصلاح الترميز للويندوز ==========
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

app = Flask(__name__)
app.secret_key = "my_super_secret_key_2026_flask"

# ========== إعدادات البريد الإلكتروني ==========
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USE_SSL'] = False
app.config['MAIL_USERNAME'] = 'khatwacode@gmail.com'
app.config['MAIL_PASSWORD'] = 'elsfxgqouitirhma'
mail = Mail(app)

# ========== إعداد رفع الملفات ==========
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

# ========== قاعدة البيانات ==========
DATABASE = 'database.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                firstname TEXT NOT NULL,
                lastname TEXT NOT NULL,
                password TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0,
                is_banned INTEGER DEFAULT 0,
                profile_picture TEXT DEFAULT 'default.png',
                last_seen TIMESTAMP
            )
        ''')
        columns = [col[1] for col in db.execute("PRAGMA table_info(users)").fetchall()]
        if 'is_admin' not in columns:
            db.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
        if 'is_banned' not in columns:
            db.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
        if 'profile_picture' not in columns:
            db.execute("ALTER TABLE users ADD COLUMN profile_picture TEXT DEFAULT 'default.png'")
        if 'last_seen' not in columns:
            db.execute("ALTER TABLE users ADD COLUMN last_seen TIMESTAMP")
            db.execute("UPDATE users SET last_seen = CURRENT_TIMESTAMP")
        
        db.execute('''
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                description TEXT,
                image_url TEXT,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        db.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('disable_signup', '0')")
        
        db.execute('''
            CREATE TABLE IF NOT EXISTS daily_stats (
                date TEXT PRIMARY KEY,
                visits INTEGER DEFAULT 0
            )
        ''')
        
        admin_email = "maro20099@gmail.com"
        admin_pass = "55555"
        admin_exists = db.execute("SELECT id FROM users WHERE email = ?", (admin_email,)).fetchone()
        if not admin_exists:
            hashed_pw = generate_password_hash(admin_pass)
            db.execute("INSERT INTO users (email, firstname, lastname, password, is_admin, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
                       (admin_email, "مروان", "رامي", hashed_pw, 1, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            db.commit()
            print("[OK] Admin created: maro20099@gmail.com / 55555")
        
        sample_courses = [
            ("python", "دورة Python المتكاملة", "https://cdn.jsdelivr.net/gh/devicons/devicon/icons/python/python-original.svg", "محتوى دورة Python"),
            ("html", "دورة HTML الأساسية", "https://cdn.jsdelivr.net/gh/devicons/devicon/icons/html5/html5-original.svg", "محتوى HTML"),
            ("css", "دورة CSS الاحترافية", "https://cdn.jsdelivr.net/gh/devicons/devicon/icons/css3/css3-original.svg", "محتوى CSS"),
            ("js", "دورة JavaScript الحديثة", "https://cdn.jsdelivr.net/gh/devicons/devicon/icons/javascript/javascript-original.svg", "محتوى JS"),
            ("vscode", "دورة VS Code", "https://cdn.jsdelivr.net/gh/devicons/devicon/icons/vscode/vscode-original.svg", "محتوى VS Code")
        ]
        for name, desc, img, content in sample_courses:
            db.execute("INSERT OR IGNORE INTO courses (name, description, image_url, content) VALUES (?, ?, ?, ?)",
                       (name, desc, img, content))
        db.commit()

init_db()

# ========== دوال مساعدة ==========
def generate_verification_code():
    return str(random.randint(100000, 999999))

def send_verification_email(email, code):
    msg = Message(subject="Khatwa - Verification Code", sender=app.config['MAIL_USERNAME'], recipients=[email])
    msg.body = f"Hello 👋\nYour verification code is: {code}\nValid for 5 minutes.\n- Khatwa Team"
    mail.send(msg)

def is_signup_disabled():
    db = get_db()
    row = db.execute("SELECT value FROM settings WHERE key = 'disable_signup'").fetchone()
    return row and row['value'] == '1'

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('user'):
            flash("يرجى تسجيل الدخول أولاً", "warning")
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('user') or not session['user'].get('is_admin'):
            flash("هذه الصفحة متاحة للأدمن فقط", "danger")
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

@app.before_request
def update_user_last_seen():
    if session.get('user'):
        user_id = session['user']['id']
        db = get_db()
        db.execute("UPDATE users SET last_seen = ? WHERE id = ?", (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), user_id))
        db.commit()
        today = datetime.now().strftime('%Y-%m-%d')
        db.execute("INSERT INTO daily_stats (date, visits) VALUES (?, 1) ON CONFLICT(date) DO UPDATE SET visits = visits + 1", (today,))
        db.commit()

def get_active_users(minutes=5):
    db = get_db()
    cutoff = (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')
    return db.execute("SELECT id, email, firstname, lastname, last_seen FROM users WHERE last_seen >= ?", (cutoff,)).fetchall()

def get_today_visits():
    db = get_db()
    today = datetime.now().strftime('%Y-%m-%d')
    row = db.execute("SELECT visits FROM daily_stats WHERE date = ?", (today,)).fetchone()
    return row['visits'] if row else 0

def get_total_visits():
    db = get_db()
    row = db.execute("SELECT SUM(visits) as total FROM daily_stats").fetchone()
    return row['total'] if row['total'] else 0

# ========== Routes العامة ==========
@app.route('/')
def landing():
    return render_template('landing.html')

@app.route('/index')
def index():
    db = get_db()
    courses = db.execute("SELECT * FROM courses").fetchall()
    return render_template('index.html', courses=courses)

@app.route('/how-to-start')
def how_to_start():
    return render_template('how_to_start.html')

@app.route('/login', methods=['GET', 'POST'])
def login_page():
    if session.get('user'):
        return redirect(url_for('index'))
    disable_signup = is_signup_disabled()
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        remember_me = request.form.get('remember_me') == 'on'
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        error = None
        if not user:
            error = "البريد الإلكتروني غير مسجل"
        elif user['is_banned']:
            error = "تم حظر حسابك، تواصل مع الدعم"
        elif not check_password_hash(user['password'], password):
            error = "كلمة المرور غير صحيحة"
        else:
            session.permanent = remember_me
            session['user'] = {
                'id': user['id'],
                'email': user['email'],
                'firstname': user['firstname'],
                'lastname': user['lastname'],
                'is_admin': user['is_admin'],
                'profile_picture': user['profile_picture']
            }
            db.execute("UPDATE users SET last_seen = ? WHERE id = ?", (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), user['id']))
            db.commit()
            next_page = request.args.get('next') or url_for('index')
            return redirect(next_page)
        return render_template('login.html', error=error, disable_signup=disable_signup)
    return render_template('login.html', disable_signup=disable_signup)

@app.route("/signup_page", methods=["GET", "POST"])
def signup_page():
    if is_signup_disabled():
        flash("عذراً، التسجيل مغلق حالياً.", "danger")
        return redirect(url_for('login_page'))
    error = None
    firstname = lastname = email = ""
    if request.method == "POST":
        firstname = request.form.get("firstname_signup", "").strip()
        lastname = request.form.get("lastname_signup", "").strip()
        email = request.form.get("signup_email", "").strip()
        password = request.form.get("password_signup", "")
        confirm = request.form.get("password_confirm", "")
        if password != confirm:
            error = "كلمتا المرور غير متطابقتين"
        elif len(password) < 6:
            error = "كلمة المرور يجب أن تكون 6 أحرف على الأقل"
        elif not re.search(r"\d", password):
            error = "كلمة المرور يجب أن تحتوي على رقم واحد على الأقل"
        else:
            db = get_db()
            existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                error = "البريد الإلكتروني مسجل بالفعل"
            else:
                session['temp_signup'] = {'firstname': firstname, 'lastname': lastname, 'email': email, 'password': password}
                code = generate_verification_code()
                session['verify_code'] = code
                session['verify_code_expiry'] = time.time() + 300
                try:
                    send_verification_email(email, code)
                    flash("تم إرسال رمز التحقق إلى بريدك الإلكتروني.", "success")
                    return redirect(url_for('verify_email'))
                except:
                    error = "حدث خطأ أثناء إرسال رمز التحقق"
                    session.pop('temp_signup', None)
    return render_template("signup_page.html", error=error, firstname=firstname, lastname=lastname, email=email)

@app.route('/verify-email', methods=['GET', 'POST'])
def verify_email():
    if 'temp_signup' not in session:
        flash("لا توجد عملية تسجيل جارية.", "warning")
        return redirect(url_for('signup_page'))
    if request.method == 'POST':
        user_code = request.form.get('code', '').strip()
        saved_code = session.get('verify_code')
        expiry = session.get('verify_code_expiry', 0)
        if not saved_code or time.time() > expiry:
            flash("انتهت صلاحية الرمز. يرجى طلب رمز جديد.", "danger")
            return redirect(url_for('resend_code'))
        if user_code == saved_code:
            temp = session['temp_signup']
            db = get_db()
            hashed_pw = generate_password_hash(temp['password'])
            db.execute("INSERT INTO users (email, firstname, lastname, password, last_seen) VALUES (?, ?, ?, ?, ?)",
                       (temp['email'], temp['firstname'], temp['lastname'], hashed_pw, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            db.commit()
            user = db.execute("SELECT * FROM users WHERE email = ?", (temp['email'],)).fetchone()
            session['user'] = {
                'id': user['id'],
                'email': user['email'],
                'firstname': user['firstname'],
                'lastname': user['lastname'],
                'is_admin': user['is_admin'],
                'profile_picture': user['profile_picture']
            }
            session.pop('temp_signup', None)
            session.pop('verify_code', None)
            session.pop('verify_code_expiry', None)
            flash("تم إنشاء الحساب بنجاح!", "success")
            return redirect(url_for('index'))
        else:
            flash("الرمز غير صحيح. حاول مرة أخرى.", "danger")
    return render_template('verify_email.html')

@app.route('/resend-code')
def resend_code():
    if 'temp_signup' not in session:
        flash("لا توجد عملية تسجيل نشطة.", "warning")
        return redirect(url_for('signup_page'))
    email = session['temp_signup']['email']
    new_code = generate_verification_code()
    session['verify_code'] = new_code
    session['verify_code_expiry'] = time.time() + 300
    try:
        send_verification_email(email, new_code)
        flash("تم إعادة إرسال رمز التحقق.", "success")
    except:
        flash("حدث خطأ أثناء إرسال الرمز.", "danger")
    return redirect(url_for('verify_email'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    db = get_db()
    user_id = session['user']['id']
    msg = None
    msg_type = None
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if request.method == 'POST':
        if 'upload_picture' in request.files:
            file = request.files['upload_picture']
            if file and allowed_file(file.filename):
                filename = secure_filename(f"{user_id}_{file.filename}")
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                db.execute("UPDATE users SET profile_picture = ? WHERE id = ?", (filename, user_id))
                db.commit()
                session['user']['profile_picture'] = filename
                msg = "تم تحديث الصورة الشخصية"
                msg_type = "success"
            else:
                msg = "نوع الملف غير مسموح"
                msg_type = "danger"
        elif 'update_profile' in request.form:
            firstname = request.form.get('first_name')
            lastname = request.form.get('last_name')
            email = request.form.get('email')
            if firstname and lastname and email:
                existing = db.execute("SELECT id FROM users WHERE email = ? AND id != ?", (email, user_id)).fetchone()
                if existing:
                    msg = "البريد الإلكتروني مستخدم من قبل حساب آخر"
                    msg_type = "danger"
                else:
                    db.execute("UPDATE users SET firstname = ?, lastname = ?, email = ? WHERE id = ?",
                               (firstname, lastname, email, user_id))
                    db.commit()
                    session['user']['firstname'] = firstname
                    session['user']['lastname'] = lastname
                    session['user']['email'] = email
                    msg = "تم تحديث البيانات"
                    msg_type = "success"
            else:
                msg = "جميع الحقول مطلوبة"
                msg_type = "danger"
        user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return render_template('profile.html', user=user, msg=msg, msg_type=msg_type)

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.route('/about')
def about():
    return render_template('about.html')

# ========== Routes الإدارة ==========
@app.route('/admin')
@admin_required
def admin_panel():
    db = get_db()
    users_count = db.execute("SELECT COUNT(*) as count FROM users").fetchone()['count']
    courses_count = db.execute("SELECT COUNT(*) as count FROM courses").fetchone()['count']
    banned_count = db.execute("SELECT COUNT(*) as count FROM users WHERE is_banned = 1").fetchone()['count']
    active_users = get_active_users(5)
    active_count = len(active_users)
    today_visits = get_today_visits()
    total_visits = get_total_visits()
    recent_users = db.execute("SELECT id, email, firstname, lastname, last_seen FROM users ORDER BY last_seen DESC LIMIT 5").fetchall()
    return render_template('admin.html', users_count=users_count, courses_count=courses_count, banned_count=banned_count,
                          active_count=active_count, active_users=active_users, today_visits=today_visits,
                          total_visits=total_visits, recent_users=recent_users)

@app.route('/admin/users')
@admin_required
def admin_users():
    db = get_db()
    users = db.execute("SELECT id, email, firstname, lastname, is_admin, is_banned, last_seen FROM users").fetchall()
    return render_template('admin_users.html', users=users)

@app.route('/admin/users/add', methods=['POST'])
@admin_required
def admin_add_user():
    email = request.form.get('email')
    firstname = request.form.get('firstname')
    lastname = request.form.get('lastname')
    password = request.form.get('password')
    is_admin = 1 if request.form.get('is_admin') else 0
    if not email or not firstname or not lastname or not password:
        flash("جميع الحقول مطلوبة", "danger")
    else:
        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("البريد الإلكتروني به مشكله ", "danger")
        else:
            hashed = generate_password_hash(password)
            db.execute("INSERT INTO users (email, firstname, lastname, password, is_admin, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
                       (email, firstname, lastname, hashed, is_admin, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
            db.commit()
            flash("تم إضافة المستخدم بنجاح", "success")
    return redirect(url_for('admin_users'))

@app.route('/admin/users/toggle-admin/<int:user_id>')
@admin_required
def admin_toggle_admin(user_id):
    if user_id == session['user']['id']:
        flash("لا يمكنك تغيير صلاحية حسابك بنفسك", "danger")
        return redirect(url_for('admin_users'))
    db = get_db()
    user = db.execute("SELECT is_admin FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        new_admin = 0 if user['is_admin'] else 1
        db.execute("UPDATE users SET is_admin = ? WHERE id = ?", (new_admin, user_id))
        db.commit()
        flash("تم تغيير صلاحية الأدمن", "success")
    return redirect(url_for('admin_users'))

@app.route('/admin/users/toggle-ban/<int:user_id>')
@admin_required
def admin_toggle_ban(user_id):
    if user_id == session['user']['id']:
        flash("لا يمكنك حظر حسابك بنفسك", "danger")
        return redirect(url_for('admin_users'))
    db = get_db()
    user = db.execute("SELECT is_banned FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        new_ban = 0 if user['is_banned'] else 1
        db.execute("UPDATE users SET is_banned = ? WHERE id = ?", (new_ban, user_id))
        db.commit()
        flash("تم تغيير حالة الحظر", "success")
    return redirect(url_for('admin_users'))

@app.route('/admin/users/delete/<int:user_id>')
@admin_required
def admin_delete_user(user_id):
    if user_id == session['user']['id']:
        flash("لا يمكنك حذف حسابك بنفسك", "danger")
        return redirect(url_for('admin_users'))
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    flash("تم حذف المستخدم", "success")
    return redirect(url_for('admin_users'))

@app.route('/admin/courses')
@admin_required
def admin_courses():
    db = get_db()
    courses = db.execute("SELECT * FROM courses ORDER BY id").fetchall()
    return render_template('admin_coursess.html', courses=courses)

@app.route('/admin/courses/add', methods=['GET', 'POST'])
@admin_required
def admin_add_course():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        image_url = request.form.get('image_url')
        content = request.form.get('content')
        if not name:
            flash("اسم الكورس مطلوب", "danger")
        else:
            db = get_db()
            try:
                db.execute("INSERT INTO courses (name, description, image_url, content) VALUES (?, ?, ?, ?)",
                           (name, description, image_url, content))
                db.commit()
                flash("تم إضافة الكورس بنجاح", "success")
                return redirect(url_for('admin_courses'))
            except sqlite3.IntegrityError:
                flash("اسم الكورس موجود مسبقاً", "danger")
    return render_template('admin_courses_form.html', action="add")

@app.route('/admin/courses/edit/<int:course_id>', methods=['GET', 'POST'])
@admin_required
def admin_edit_course(course_id):
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if not course:
        flash("الكورس غير موجود", "danger")
        return redirect(url_for('admin_courses'))
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        image_url = request.form.get('image_url')
        content = request.form.get('content')
        if not name:
            flash("اسم الكورس مطلوب", "danger")
        else:
            try:
                db.execute("UPDATE courses SET name = ?, description = ?, image_url = ?, content = ? WHERE id = ?",
                           (name, description, image_url, content, course_id))
                db.commit()
                flash("تم تعديل الكورس بنجاح", "success")
                return redirect(url_for('admin_courses'))
            except sqlite3.IntegrityError:
                flash("اسم الكورس موجود مسبقاً", "danger")
    return render_template('admin_courses_form.html', action="edit", course=course)

@app.route('/admin/courses/delete/<int:course_id>')
@admin_required
def admin_delete_course(course_id):
    db = get_db()
    db.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    db.commit()
    flash("تم حذف الكورس بنجاح", "success")
    return redirect(url_for('admin_courses'))

@app.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    db = get_db()
    if request.method == 'POST':
        disable_signup = '1' if request.form.get('disable_signup') else '0'
        db.execute("UPDATE settings SET value = ? WHERE key = 'disable_signup'", (disable_signup,))
        db.commit()
        flash("تم حفظ الإعدادات", "success")
        return redirect(url_for('admin_settings'))
    disable_signup = db.execute("SELECT value FROM settings WHERE key = 'disable_signup'").fetchone()['value'] == '1'
    return render_template('admin_settings.html', disable_signup=disable_signup)

@app.route('/course/<name>')
@login_required
def course(name):
    allowed = ["python", "html", "css", "js", "vscode"]
    if name not in allowed:
        return "Course not found", 404
    return render_template(f"course/{name}.html")
@app.route('/admin/a2a')
@admin_required
def admin_a2a():
    return render_template('admin_a2a.html')


if __name__ == "__main__":
    app.run(debug=True)