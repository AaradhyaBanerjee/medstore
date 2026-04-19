from flask import Flask, render_template, request, redirect
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///medstore.db'

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# ─────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────

class User(UserMixin, db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    email    = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))

class Medicine(db.Model):
    id              = db.Column(db.Integer, primary_key=True)
    name            = db.Column(db.String(100))
    expiry          = db.Column(db.String(50))
    about           = db.Column(db.String(200))
    category        = db.Column(db.String(100), default='General')
    quantity        = db.Column(db.Integer, default=0)
    low_stock_limit = db.Column(db.Integer, default=10)
    user_id         = db.Column(db.Integer, db.ForeignKey('user.id'))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ─────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────

CATEGORIES = [
    'General', 'Antibiotic', 'Painkiller', 'Vitamin',
    'Antacid', 'Antifungal', 'Antihistamine', 'Antiviral',
    'Steroid', 'Syrup', 'Injection', 'Other'
]

def days_until_expiry(expiry_str):
    try:
        exp = date.fromisoformat(expiry_str)
        return (exp - date.today()).days
    except:
        return 9999

# ─────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────

# HOME
@app.route("/")
@login_required
def home():
    sort = request.args.get('sort', 'name')
    cat  = request.args.get('category', 'All')

    query = Medicine.query.filter_by(user_id=current_user.id)
    if cat and cat != 'All':
        query = query.filter_by(category=cat)

    medicines = query.all()

    if sort == 'expiry':
        medicines.sort(key=lambda m: days_until_expiry(m.expiry))
    elif sort == 'quantity':
        medicines.sort(key=lambda m: m.quantity)
    else:
        medicines.sort(key=lambda m: m.name.lower())

    all_meds      = Medicine.query.filter_by(user_id=current_user.id).all()
    expiry_alerts = [m for m in all_meds if 0 <= days_until_expiry(m.expiry) <= 30]
    expired       = [m for m in all_meds if days_until_expiry(m.expiry) < 0]
    low_stock     = [m for m in all_meds if m.quantity <= m.low_stock_limit]

    return render_template(
        "index.html",
        medicines     = medicines,
        categories    = CATEGORIES,
        selected_cat  = cat,
        selected_sort = sort,
        expiry_alerts = expiry_alerts,
        expired       = expired,
        low_stock     = low_stock,
        days_until    = days_until_expiry,
    )

# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email    = request.form.get("email")
        password = request.form.get("password")
        existing = User.query.filter_by(email=email).first()
        if existing:
            return render_template("register.html", error="Email already registered. Please login.")
        user = User(email=email, password=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        return redirect("/login")
    return render_template("register.html")

# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        email    = request.form.get("email")
        password = request.form.get("password")
        user     = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect("/")
        else:
            error = "Invalid email or password. Please try again."
    return render_template("login.html", error=error)

# LOGOUT
@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect("/login")

# ADD MEDICINE
@app.route("/add", methods=["POST"])
@login_required
def add():
    med = Medicine(
        name            = request.form.get("name"),
        expiry          = request.form.get("expiry"),
        about           = request.form.get("about"),
        category        = request.form.get("category", "General"),
        quantity        = int(request.form.get("quantity", 0)),
        low_stock_limit = int(request.form.get("low_stock_limit", 10)),
        user_id         = current_user.id
    )
    db.session.add(med)
    db.session.commit()
    return redirect("/")

# DELETE MEDICINE
@app.route("/delete/<int:id>", methods=["POST"])
@login_required
def delete(id):
    med = Medicine.query.get(id)
    if med and med.user_id == current_user.id:
        db.session.delete(med)
        db.session.commit()
    return redirect("/")

# UPDATE QUANTITY
@app.route("/update_qty/<int:id>", methods=["POST"])
@login_required
def update_qty(id):
    med = Medicine.query.get(id)
    if med and med.user_id == current_user.id:
        med.quantity = int(request.form.get("quantity", med.quantity))
        db.session.commit()
    return redirect("/")

# SEARCH
@app.route("/search", methods=["GET", "POST"])
@login_required
def search():
    result      = None
    suggestions = []
    message     = None

    if request.method == "POST":
        query     = request.form.get("name", "").strip().lower()
        medicines = Medicine.query.filter_by(user_id=current_user.id).all()

        for med in medicines:
            name = med.name.lower()
            if name == query:
                result = med
            elif name.startswith(query):
                suggestions.append(med.name)

        if result:
            suggestions = []
        elif not suggestions:
            message = f'No medicine named "{query}" found in your store.'

    return render_template("search.html", result=result, suggestions=suggestions, message=message)

# CHANGE PASSWORD
@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    error   = None
    success = None

    if request.method == "POST":
        current  = request.form.get("current_password")
        new_pwd  = request.form.get("new_password")
        confirm  = request.form.get("confirm_password")

        if not check_password_hash(current_user.password, current):
            error = "Current password is incorrect."
        elif len(new_pwd) < 6:
            error = "New password must be at least 6 characters."
        elif new_pwd != confirm:
            error = "New passwords do not match."
        else:
            current_user.password = generate_password_hash(new_pwd)
            db.session.commit()
            success = "Password changed successfully!"

    return render_template("change_password.html", error=error, success=success)

# ─────────────────────────────────────────
# RUN
# ─────────────────────────────────────────

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
