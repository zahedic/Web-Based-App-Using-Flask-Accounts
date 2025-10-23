from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'replace_this_with_a_strong_secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ----------------- Models (4 tables) -----------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    accounts = db.relationship('Account', backref='owner', lazy=True)
    transactions = db.relationship('Transaction', backref='user', lazy=True)

class Account(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    account_name = db.Column(db.String(120), nullable=False)
    balance = db.Column(db.Float, default=0.0)
    transactions = db.relationship('Transaction', backref='account', lazy=True)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # 'income' or 'expense'
    transactions = db.relationship('Transaction', backref='category', lazy=True)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey('account.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    note = db.Column(db.String(300))

# ----------------- Helpers -----------------
def current_user():
    uid = session.get('user_id')
    if uid:
        return User.query.get(uid)
    return None

# ----------------- Routes -----------------
@app.route('/')
def index():
    if current_user():
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# ----- Register -----
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user():
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']

        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'warning')
            return redirect(url_for('register'))

        hashed = generate_password_hash(password)
        user = User(name=name, email=email, password=hashed)
        db.session.add(user)
        db.session.commit()

        # create default account and some categories for this user
        acc = Account(user_id=user.id, account_name='Cash', balance=0.0)
        db.session.add(acc)
        db.session.commit()

        # global categories (only create if not exist)
        if not Category.query.filter_by(name='Salary', type='income').first():
            db.session.add(Category(name='Salary', type='income'))
        if not Category.query.filter_by(name='Others Income', type='income').first():
            db.session.add(Category(name='Others Income', type='income'))
        if not Category.query.filter_by(name='Food', type='expense').first():
            db.session.add(Category(name='Food', type='expense'))
        if not Category.query.filter_by(name='Transport', type='expense').first():
            db.session.add(Category(name='Transport', type='expense'))
        db.session.commit()

        flash('Registration successful. Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

# ----- Login -----
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            flash(f'Welcome, {user.name}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password', 'danger')
            return redirect(url_for('login'))

    return render_template('login.html')

# ----- Logout -----
@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Logged out successfully', 'info')
    return redirect(url_for('login'))

# ----- Dashboard -----
@app.route('/dashboard')
def dashboard():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))

    # totals
    # total income
    total_income = db.session.query(db.func.sum(Transaction.amount)).join(Category).filter(
        Transaction.user_id==user.id, Category.type=='income').scalar() or 0.0
    # total expense
    total_expense = db.session.query(db.func.sum(Transaction.amount)).join(Category).filter(
        Transaction.user_id==user.id, Category.type=='expense').scalar() or 0.0
    balance = total_income - total_expense

    # recent transactions
    recent = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.date.desc()).limit(10).all()
    accounts = Account.query.filter_by(user_id=user.id).all()
    return render_template('dashboard.html', user=user, income=total_income, expense=total_expense, balance=balance, recent=recent, accounts=accounts)

# ----- Add Account -----
@app.route('/accounts/add', methods=['GET', 'POST'])
def add_account():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    if request.method == 'POST':
        name = request.form['account_name'].strip()
        balance = float(request.form.get('balance', 0) or 0)
        acc = Account(user_id=user.id, account_name=name, balance=balance)
        db.session.add(acc)
        db.session.commit()
        flash('Account added', 'success')
        return redirect(url_for('dashboard'))
    return render_template('add_account.html')

# ----- Add Category -----
@app.route('/categories/add', methods=['GET', 'POST'])
def add_category():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    if request.method == 'POST':
        name = request.form['name'].strip()
        ctype = request.form['type']
        cat = Category(name=name, type=ctype)
        db.session.add(cat)
        db.session.commit()
        flash('Category added', 'success')
        return redirect(url_for('add_transaction'))
    return render_template('add_category.html')

# ----- Add Transaction -----
@app.route('/transactions/add', methods=['GET', 'POST'])
def add_transaction():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    accounts = Account.query.filter_by(user_id=user.id).all()
    categories = Category.query.all()
    if request.method == 'POST':
        account_id = int(request.form['account_id'])
        category_id = int(request.form['category_id'])
        amount = float(request.form['amount'])
        note = request.form.get('note', '').strip()
        date_str = request.form.get('date')
        if date_str:
            date = datetime.strptime(date_str, '%Y-%m-%d')
        else:
            date = datetime.utcnow()

        tr = Transaction(user_id=user.id, account_id=account_id, category_id=category_id, amount=amount, note=note, date=date)
        db.session.add(tr)

        # update account balance depending on category type
        category = Category.query.get(category_id)
        account = Account.query.get(account_id)
        if category.type == 'income':
            account.balance += amount
        else:
            account.balance -= amount

        db.session.commit()
        flash('Transaction added', 'success')
        return redirect(url_for('dashboard'))

    return render_template('add_transaction.html', accounts=accounts, categories=categories)

# ----- View Transactions -----
@app.route('/transactions')
def transactions():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    txs = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.date.desc()).all()
    return render_template('transactions.html', transactions=txs)

# ----- Report (by date range) -----
@app.route('/report', methods=['GET', 'POST'])
def report():
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))

    from_date = None
    to_date = None
    transactions = []
    total_income = total_expense = 0.0

    if request.method == 'POST':
        fd = request.form.get('from_date')
        td = request.form.get('to_date')
        try:
            from_date = datetime.strptime(fd, '%Y-%m-%d') if fd else None
            to_date = datetime.strptime(td, '%Y-%m-%d') if td else None
        except:
            flash('Invalid date format', 'danger')
            return redirect(url_for('report'))

        q = Transaction.query.filter_by(user_id=user.id)
        if from_date:
            q = q.filter(Transaction.date >= from_date)
        if to_date:
            # include whole day
            q = q.filter(Transaction.date <= to_date)
        transactions = q.order_by(Transaction.date.desc()).all()

        # sums
        total_income = sum(t.amount for t in transactions if t.category.type == 'income')
        total_expense = sum(t.amount for t in transactions if t.category.type == 'expense')

    return render_template('report.html', transactions=transactions, total_income=total_income, total_expense=total_expense, from_date=from_date, to_date=to_date)

# ----- Delete Transaction (simple) -----
@app.route('/transactions/delete/<int:id>')
def delete_transaction(id):
    user = current_user()
    if not user:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    tr = Transaction.query.get_or_404(id)
    # adjust account balance back
    cat = tr.category
    acc = tr.account
    if cat.type == 'income':
        acc.balance -= tr.amount
    else:
        acc.balance += tr.amount
    db.session.delete(tr)
    db.session.commit()
    flash('Transaction deleted', 'info')
    return redirect(url_for('transactions'))


# ----------------- Initialize DB & run -----------------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)

