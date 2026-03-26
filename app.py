from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'balaji-cold-drinks-secret-key-2024-xyz')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, 'balaji.db')

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, role TEXT DEFAULT 'user',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL, name TEXT NOT NULL,
        brand TEXT DEFAULT '', category TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0, unit TEXT NOT NULL DEFAULT 'bottle',
        price REAL NOT NULL DEFAULT 0.0, mrp REAL NOT NULL DEFAULT 0.0,
        supplier TEXT DEFAULT '', expiry_date TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id))''')
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
        type TEXT NOT NULL, quantity INTEGER NOT NULL,
        price REAL NOT NULL, total REAL NOT NULL,
        customer TEXT DEFAULT '', note TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (product_id) REFERENCES products(id))''')
    c.execute('''CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT NOT NULL,
        phone TEXT DEFAULT '', subject TEXT DEFAULT '',
        message TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
    if not c.execute("SELECT id FROM users WHERE email='admin@example.com'").fetchone():
        c.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
            ('Administrator','admin@example.com',generate_password_hash('admin123'),'admin'))
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def dec(*a,**kw):
        if 'user_id' not in session:
            flash('Please login to continue.','warning')
            return redirect(url_for('login'))
        return f(*a,**kw)
    return dec

def admin_required(f):
    @wraps(f)
    def dec(*a,**kw):
        if 'user_id' not in session: return redirect(url_for('login'))
        if session.get('role')!='admin':
            flash('Admin access required.','danger')
            return redirect(url_for('dashboard'))
        return f(*a,**kw)
    return dec

@app.route('/')
def index(): return render_template('index.html')

@app.route('/about')
def about(): return render_template('about.html')

@app.route('/features')
def features(): return render_template('features.html')

@app.route('/contact', methods=['GET','POST'])
def contact():
    if request.method=='POST':
        name=request.form.get('name','').strip()
        email=request.form.get('email','').strip()
        phone=request.form.get('phone','').strip()
        subject=request.form.get('subject','').strip()
        message=request.form.get('message','').strip()
        if not name or not email or not message:
            flash('Please fill all required fields.','danger')
        else:
            conn=get_db()
            conn.execute("INSERT INTO contacts (name,email,phone,subject,message) VALUES (?,?,?,?,?)",
                (name,email,phone,subject,message))
            conn.commit(); conn.close()
            flash('Message sent! We will contact you soon.','success')
            return redirect(url_for('contact'))
    return render_template('contact.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if 'user_id' in session: return redirect(url_for('dashboard'))
    if request.method=='POST':
        name=request.form.get('name','').strip()
        email=request.form.get('email','').strip()
        password=request.form.get('password','')
        confirm=request.form.get('confirm_password','')
        if not name or not email or not password:
            flash('All fields are required.','danger')
        elif password!=confirm:
            flash('Passwords do not match.','danger')
        elif len(password)<6:
            flash('Password must be at least 6 characters.','danger')
        else:
            conn=get_db()
            if conn.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():
                flash('Email already registered.','danger'); conn.close()
            else:
                conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                    (name,email,generate_password_hash(password)))
                conn.commit(); conn.close()
                flash('Account created! Please login.','success')
                return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if 'user_id' in session: return redirect(url_for('dashboard'))
    if request.method=='POST':
        email=request.form.get('email','').strip()
        password=request.form.get('password','')
        conn=get_db()
        user=conn.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password'],password):
            session['user_id']=user['id']; session['name']=user['name']
            session['email']=user['email']; session['role']=user['role']
            flash(f'Welcome back, {user["name"]}!','success')
            return redirect(url_for('admin') if user['role']=='admin' else url_for('dashboard'))
        flash('Invalid email or password.','danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear(); flash('Logged out successfully.','info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    uid=session['user_id']; conn=get_db()
    products=conn.execute('SELECT * FROM products WHERE user_id=? ORDER BY updated_at DESC',(uid,)).fetchall()
    total_products=len(products)
    total_stock=sum(p['quantity'] for p in products)
    total_value=sum(p['quantity']*p['price'] for p in products)
    low_stock=[p for p in products if p['quantity']<10]
    recent_sales=conn.execute(
        'SELECT s.*,p.name as pname FROM sales s JOIN products p ON s.product_id=p.id WHERE s.user_id=? ORDER BY s.created_at DESC LIMIT 10',(uid,)).fetchall()
    today=datetime.now().strftime('%Y-%m-%d')
    today_sales=conn.execute(
        "SELECT COALESCE(SUM(total),0) FROM sales WHERE user_id=? AND type='OUT' AND created_at LIKE ?",(uid,today+'%')).fetchone()[0]
    categories=conn.execute(
        'SELECT category,COUNT(*) as cnt,SUM(quantity) as total FROM products WHERE user_id=? GROUP BY category',(uid,)).fetchall()
    monthly=conn.execute(
        "SELECT strftime('%m',created_at) as mon,COALESCE(SUM(total),0) as rev FROM sales WHERE user_id=? AND type='OUT' GROUP BY mon ORDER BY mon",(uid,)).fetchall()
    conn.close()
    return render_template('dashboard.html',products=products,total_products=total_products,
        total_stock=total_stock,total_value=total_value,low_stock=low_stock,
        recent_sales=recent_sales,today_sales=today_sales,categories=categories,monthly=monthly)

@app.route('/product/add', methods=['POST'])
@login_required
def add_product():
    uid=session['user_id']
    name=request.form.get('name','').strip()
    category=request.form.get('category','').strip()
    if not name or not category:
        flash('Name and category required.','danger')
        return redirect(url_for('dashboard'))
    conn=get_db()
    conn.execute("INSERT INTO products (user_id,name,brand,category,quantity,unit,price,mrp,supplier,expiry_date,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (uid,name,request.form.get('brand','').strip(),category,
         int(request.form.get('quantity',0)),request.form.get('unit','bottle'),
         float(request.form.get('price',0)),float(request.form.get('mrp',0)),
         request.form.get('supplier','').strip(),request.form.get('expiry_date','').strip(),
         request.form.get('notes','').strip()))
    conn.commit(); conn.close()
    flash(f'"{name}" added to inventory.','success')
    return redirect(url_for('dashboard'))

@app.route('/product/edit/<int:pid>', methods=['POST'])
@login_required
def edit_product(pid):
    uid=session['user_id']; conn=get_db()
    if not conn.execute('SELECT id FROM products WHERE id=? AND user_id=?',(pid,uid)).fetchone():
        flash('Product not found.','danger'); conn.close(); return redirect(url_for('dashboard'))
    now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn.execute("UPDATE products SET name=?,brand=?,category=?,quantity=?,unit=?,price=?,mrp=?,supplier=?,expiry_date=?,notes=?,updated_at=? WHERE id=?",
        (request.form.get('name','').strip(),request.form.get('brand','').strip(),
         request.form.get('category','').strip(),int(request.form.get('quantity',0)),
         request.form.get('unit','bottle'),float(request.form.get('price',0)),
         float(request.form.get('mrp',0)),request.form.get('supplier','').strip(),
         request.form.get('expiry_date','').strip(),request.form.get('notes','').strip(),now,pid))
    conn.commit(); conn.close()
    flash('Product updated.','success')
    return redirect(url_for('dashboard'))

@app.route('/product/delete/<int:pid>')
@login_required
def delete_product(pid):
    uid=session['user_id']; conn=get_db()
    if conn.execute('SELECT id FROM products WHERE id=? AND user_id=?',(pid,uid)).fetchone():
        conn.execute('DELETE FROM products WHERE id=?',(pid,))
        conn.commit(); flash('Product deleted.','info')
    else: flash('Product not found.','danger')
    conn.close(); return redirect(url_for('dashboard'))

@app.route('/sale/add', methods=['POST'])
@login_required
def add_sale():
    uid=session['user_id']
    pid=int(request.form.get('product_id',0))
    stype=request.form.get('type','OUT')
    qty=int(request.form.get('quantity',1))
    price=float(request.form.get('price',0))
    conn=get_db()
    p=conn.execute('SELECT * FROM products WHERE id=? AND user_id=?',(pid,uid)).fetchone()
    if not p: flash('Product not found.','danger'); conn.close(); return redirect(url_for('dashboard'))
    new_qty=p['quantity']+qty if stype=='IN' else p['quantity']-qty
    if new_qty<0: flash('Insufficient stock.','danger'); conn.close(); return redirect(url_for('dashboard'))
    now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn.execute('UPDATE products SET quantity=?,updated_at=? WHERE id=?',(new_qty,now,pid))
    conn.execute("INSERT INTO sales (user_id,product_id,type,quantity,price,total,customer,note) VALUES (?,?,?,?,?,?,?,?)",
        (uid,pid,stype,qty,price,qty*price,
         request.form.get('customer','').strip(),request.form.get('note','').strip()))
    conn.commit(); conn.close()
    flash(f'{"Sale" if stype=="OUT" else "Stock IN"} recorded. New stock: {new_qty}','success')
    return redirect(url_for('dashboard'))

@app.route('/admin')
@admin_required
def admin():
    conn=get_db()
    users=conn.execute('SELECT * FROM users ORDER BY created_at DESC').fetchall()
    products=conn.execute('SELECT p.*,u.name as uname FROM products p JOIN users u ON p.user_id=u.id ORDER BY p.updated_at DESC').fetchall()
    sales=conn.execute('SELECT s.*,p.name as pname,u.name as uname FROM sales s JOIN products p ON s.product_id=p.id JOIN users u ON s.user_id=u.id ORDER BY s.created_at DESC LIMIT 50').fetchall()
    contacts=conn.execute('SELECT * FROM contacts ORDER BY created_at DESC LIMIT 30').fetchall()
    total_value=sum(p['quantity']*p['price'] for p in products)
    total_revenue=conn.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE type='OUT'").fetchone()[0]
    conn.close()
    return render_template('admin.html',users=users,products=products,sales=sales,
        contacts=contacts,total_value=total_value,total_revenue=total_revenue)

@app.route('/admin/delete_user/<int:uid>')
@admin_required
def delete_user(uid):
    if uid==session['user_id']: flash('Cannot delete yourself.','danger'); return redirect(url_for('admin'))
    conn=get_db(); conn.execute('DELETE FROM users WHERE id=?',(uid,)); conn.commit(); conn.close()
    flash('User deleted.','info'); return redirect(url_for('admin'))

# ── RUN INIT ON STARTUP ──────────────────────────────────────────────────────────
init_db()

if __name__=='__main__':
    app.run(debug=False, host='0.0.0.0')
