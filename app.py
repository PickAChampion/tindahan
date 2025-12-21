from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_pymongo import PyMongo
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import os
from datetime import datetime, timedelta
from bson.objectid import ObjectId
from functools import wraps
import re

load_dotenv()

app = Flask(__name__)

# CONFIGURATION
app.config["MONGO_URI"] = os.getenv("MONGO_URI")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-fallback-do-not-use-in-prod")

if not app.config["MONGO_URI"]:
    raise RuntimeError("MONGO_URI is not set in .env file")

# Initialize MongoDB
mongo = PyMongo(app)
db = mongo.db

# --- UTILITY FUNCTIONS ---

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first', 'error')
            return redirect(url_for('auth'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_role = session.get('role', 'Sales Associate') # Default to lowest access if missing
            
            # 'Admin' is the superuser and can access EVERYTHING
            if user_role == 'Admin':
                return f(*args, **kwargs)
            
            # Check if user's role is in the allowed list for this specific page
            if user_role in allowed_roles:
                return f(*args, **kwargs)
            else:
                flash('You do not have permission to access this page.', 'error')
                return redirect(url_for('index'))
        return decorated_function
    return decorator

# --- AUTHENTICATION ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/auth', methods=['GET', 'POST'])
def auth():
    """Authentication page - handle login and registration"""
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'signup':
            first_name = request.form.get('first_name')
            last_name = request.form.get('last_name')
            email = request.form.get('email', '').strip()
            password = request.form.get('password')
            confirm_password = request.form.get('confirm_password')
            
            # 1. Basic Validation
            if not first_name or not last_name or not password:
                flash('First name, last name, and password are required', 'error')
                return redirect(url_for('auth'))
            
            if password != confirm_password:
                flash('Passwords do not match', 'error')
                return redirect(url_for('auth'))

            if len(password) < 6:
                flash('Password must be at least 6 characters', 'error')
                return redirect(url_for('auth'))

            # --- NEW SECURITY: WHITELIST CHECK ---
            # Instead of guessing the role from the email, we look it up in the database!
            
            # Check if this person is in the "Authorized List" (db.employees)
            employee_record = db.employees.find_one({'email': email})
            
            if not employee_record:
                flash('Registration Rejected: You are not on the authorized employee list. Please contact the Store Manager.', 'error')
                return redirect(url_for('auth'))
            
            # Use the role ASSIGNED by the Manager/System, not the user
            role = employee_record['role']
            # -------------------------------------

            # 4. Check if user account already exists (Double registration)
            if db.users.find_one({'email': email}):
                flash('Account already active. Please login instead.', 'error')
                return redirect(url_for('auth'))
            
            # 5. Insert new user
            db.users.insert_one({
                'first_name': first_name,
                'last_name': last_name,
                'email': email,
                'password': generate_password_hash(password),
                'role': role, # <--- Comes from the whitelist now
                'created_at': datetime.utcnow()
            })
            flash(f'Registration successful! Welcome to the team, {role}.', 'success')
            return redirect(url_for('auth'))
        
        elif action == 'login':
            login_input = request.form.get('username')
            password = request.form.get('password')
            
            if not login_input or not password:
                flash('Email and password are required', 'error')
                return redirect(url_for('auth'))
            
            user = db.users.find_one({'email': login_input})
            if not user or not check_password_hash(user['password'], password):
                flash('Invalid email or password', 'error')
                return redirect(url_for('auth'))
            
            # 🔒 SECURITY FIX: Check if user is still authorized
            is_authorized = db.employees.find_one({'email': login_input})
            if not is_authorized:
                flash('⚠️ Your account has been deactivated. Contact the administrator for access.', 'error')
                return redirect(url_for('auth'))
            
            session['user_id'] = str(user['_id'])
            session['first_name'] = user.get('first_name', '')
            session['last_name'] = user.get('last_name', '')
            session['email'] = user.get('email', '')
            session['role'] = user.get('role', 'Sales Associate') # Default safety
            
            flash(f'Welcome, {user["first_name"]}!', 'success')
            
            # Redirect based on Role
            if session['role'] == 'Inventory Manager':
                return redirect(url_for('inventory'))
            else:
                return redirect(url_for('customer_management'))
    
    return render_template('auth.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

# --- FORGOT PASSWORD (MASTER KEY METHOD) ---
@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    MASTER_KEY = "galve123" 
    
    if request.method == 'POST':
        email = request.form.get('email')
        master_key_input = request.form.get('master_key')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        user = db.users.find_one({'email': email})
        if not user:
            flash('Email not found in system.', 'error')
            return redirect(url_for('forgot_password'))

        if master_key_input != MASTER_KEY:
            flash('Invalid Master Recovery Key. Ask your Admin.', 'error')
            return redirect(url_for('forgot_password'))

        if new_password != confirm_password:
            flash('New passwords do not match.', 'error')
            return redirect(url_for('forgot_password'))
        
        if len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return redirect(url_for('forgot_password'))

        db.users.update_one(
            {'_id': user['_id']},
            {'$set': {'password': generate_password_hash(new_password)}}
        )
        
        flash('Password reset successful! You can now login.', 'success')
        return redirect(url_for('auth'))

    return render_template('forgot_password.html')

# --- CUSTOMER MANAGEMENT ---
@app.route('/customers', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Sales Associate']) 
def customer_management():
    if request.method == 'POST':
        raw_name = request.form.get('name')
        name = raw_name.strip() if raw_name else None
        
        contact_number = request.form.get('contact_number')
        address = request.form.get('address')
        
        if not name:
            flash('Name is required', 'error')
            return redirect(url_for('customer_management'))
        
        existing_customer = db.customers.find_one({"name": {"$regex": f"^{name}$", "$options": "i"}})
        if existing_customer:
            flash(f'Customer "{name}" already exists!', 'error')
            return redirect(url_for('customer_management'))
        
        db.customers.insert_one({
            'name': name,
            'contact_number': contact_number,
            'address': address,
            'created_at': datetime.utcnow()
        })
        flash('Customer added', 'success')
        return redirect(url_for('customer_management'))

    customers = list(db.customers.find())
    total_customers = db.customers.count_documents({})
    with_contact = db.customers.count_documents({'contact_number': {'$exists': True, '$ne': ''}})
    with_address = db.customers.count_documents({'address': {'$exists': True, '$ne': ''}})
    
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    try:
        new_customers = db.customers.count_documents({'created_at': {'$gte': thirty_days_ago}})
    except Exception:
        new_customers = 0

    return render_template('customerManagement.html',
                            customers=customers,
                            total_customers=total_customers,
                            with_contact=with_contact,
                            with_address=with_address,
                            new_customers=new_customers)

@app.route('/customers/<id>/edit', methods=['POST'])
@login_required
@role_required(['Admin', 'Sales Associate'])
def edit_customer(id):
    name = request.form.get('name')
    contact_number = request.form.get('contact_number')
    address = request.form.get('address')
    
    if not name:
        flash('Name is required', 'error')
        return redirect(url_for('customer_management'))
    
    db.customers.update_one(
        {'_id': ObjectId(id)},
        {'$set': {
            'name': name,
            'contact_number': contact_number,
            'address': address
        }}
    )
    flash('Customer updated', 'success')
    return redirect(url_for('customer_management'))

@app.route('/customers/<id>/delete', methods=['POST'])
@login_required
@role_required(['Admin', 'Sales Associate'])
def delete_customer(id):
    db.customers.delete_one({'_id': ObjectId(id)})
    flash('Customer deleted', 'info')
    return redirect(url_for('customer_management'))

# --- CUSTOMER HISTORY ---
@app.route('/customers/<id>/history')
@login_required
@role_required(['Admin', 'Sales Associate'])
def view_customer_history(id):
    try:
        customer = db.customers.find_one({'_id': ObjectId(id)})
    except:
        flash('Invalid Customer ID', 'error')
        return redirect(url_for('customer_management'))

    if not customer:
        flash('Customer not found', 'error')
        return redirect(url_for('customer_management'))

    clean_name = customer['name'].strip()
    import re
    regex_pattern = f"^\\s*{re.escape(clean_name)}\\s*$"

    sales = list(db.sales.find({
        'customer_name': {'$regex': regex_pattern, '$options': 'i'}
    }).sort('date', -1))

    return render_template('customer_history.html', customer=customer, sales=sales)

# --- INVENTORY MANAGEMENT ---
LOW_STOCK_THRESHOLD = 10

@app.route('/inventory', methods=['GET'])
@login_required
@role_required(['Admin', 'Inventory Manager']) 
def inventory():
    selected_supplier = request.args.get('supplier')
    
    query = {}
    if selected_supplier:
        query['supplier_name'] = selected_supplier

    items = list(db.products.find(query))

    registered_suppliers = list(db.suppliers.find().sort('supplier_name', 1))
    all_supplier_names = [s['supplier_name'] for s in registered_suppliers]
    
    for item in items:
        qty = item.get('quantity', 0)
        item['is_low_stock'] = qty <= LOW_STOCK_THRESHOLD

    items.sort(key=lambda x: (not x['is_low_stock'], x.get('product_name', '').lower()))

    return render_template(
        'inventory.html', 
        items=items, 
        low_stock_threshold=LOW_STOCK_THRESHOLD,
        all_suppliers=all_supplier_names,
        registered_suppliers=registered_suppliers,
        selected_supplier=selected_supplier
    )

@app.route('/inventory/add', methods=['POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def add_inventory():
    action_type = request.form.get('action_type')
    
    # 1. LOGIC FOR RESTOCKING EXISTING PRODUCT
    if action_type == 'restock':
        product_id = request.form.get('product_id') # We use ID for precision
        try:
            quantity = int(request.form.get('quantity') or 0)
        except (ValueError, TypeError):
            quantity = 0

        if not product_id or quantity <= 0:
            flash('Invalid product or quantity', 'error')
            return redirect(url_for('inventory'))

        # Find specific product by ID
        existing_product = db.products.find_one({'_id': ObjectId(product_id)})
        
        if not existing_product:
            flash('Product not found in inventory', 'error')
            return redirect(url_for('inventory'))
        
        unit_price = existing_product.get('unit_price', 0)
        restock_cost = round(unit_price * quantity, 2)
        
        # Update by ID (Correctly targets specific supplier)
        db.products.update_one(
            {'_id': ObjectId(product_id)},
            {'$inc': {'quantity': quantity}}
        )
        
        # Record Expense
        if restock_cost > 0:
            db.expenses.insert_one({
                'description': f"Restock: {existing_product['product_name']} ({quantity} pcs) - Supplier: {existing_product.get('supplier_name')}",
                'category': "Restocking",
                'amount': restock_cost,
                'date': datetime.now().strftime("%Y-%m-%d"),
                'recorded_by': session.get('email'),
                'created_at': datetime.utcnow()
            })
        
        flash(f'Stock added! {quantity} units restocked. Cost: ₱{restock_cost}', 'success')
    
    # 2. LOGIC FOR ADDING A BRAND NEW ENTRY
    else: 
        product_name = request.form.get('product_name', '').strip()
        supplier_name = request.form.get('supplier_name')
        
        try:
            quantity = int(request.form.get('quantity') or 0)
            unit_price = float(request.form.get('unit_price') or 0.0)
        except (ValueError, TypeError):
            quantity = 0
            unit_price = 0.0

        # CRITICAL FIX: Check for Name + Supplier combination
        existing_product = db.products.find_one({
            'product_name': product_name,
            'supplier_name': supplier_name
        })
        
        if existing_product:
            flash(f'Product "{product_name}" from "{supplier_name}" already exists! Use "Add Stock" instead.', 'error')
            return redirect(url_for('inventory'))
        
        initial_cost = round(unit_price * quantity, 2)
        
        db.products.insert_one({
            'product_name': product_name,
            'unit_price': unit_price,
            'quantity': quantity,
            'supplier_name': supplier_name,
            'created_at': datetime.utcnow()
        })
        
        if initial_cost > 0:
            db.expenses.insert_one({
                'description': f"New Entry: {product_name} ({quantity} pcs) from {supplier_name}",
                'category': "Restocking",
                'amount': initial_cost,
                'date': datetime.now().strftime("%Y-%m-%d"),
                'recorded_by': session.get('email'),
                'created_at': datetime.utcnow()
            })
        
        flash(f'New product entry added successfully!', 'success')
    
    return redirect(url_for('inventory'))


@app.route('/inventory/<id>/edit', methods=['POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def edit_inventory(id):
    product_name = request.form.get('product_name')
    supplier_name = request.form.get('supplier_name')
    
    if not product_name:
        flash('Product name is required', 'error')
        return redirect(url_for('inventory'))
    
    try:
        quantity = int(request.form.get('quantity') or 0)
        unit_price = float(request.form.get('unit_price') or 0.0)
    except (ValueError, TypeError):
        quantity = 0
        unit_price = 0.0
    
    db.products.update_one(
        {'_id': ObjectId(id)},
        {'$set': {
            'product_name': product_name,
            'quantity': quantity,
            'unit_price': unit_price,
            'supplier_name': supplier_name
        }}
    )
    flash('Product updated', 'success')
    return redirect(url_for('inventory'))

@app.route('/inventory/<id>/delete', methods=['POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def delete_inventory(id):
    db.products.delete_one({'_id': ObjectId(id)})
    flash('Product removed', 'info')
    return redirect(url_for('inventory'))


# --- SALES TRACKING ---

@app.route('/sales', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Sales Associate'])
def sales_tracking():
    # 1. Always fetch the latest data from the DB
    inventory_items = list(db.products.find())
    customers_list = list(db.customers.find().sort("name", 1))

    if request.method == 'POST':
        product_id = request.form.get('product_id')
        quantity = request.form.get('quantity')
        price = request.form.get('price')
        customer_name_input = request.form.get('customer_name')

        if not product_id or not quantity or not price:
            flash("All fields are required!", "error")
            return redirect(url_for('sales_tracking'))

        try:
            quantity = int(quantity)
            price = float(price)
        except ValueError:
            flash("Invalid number format.", "error")
            return redirect(url_for('sales_tracking'))

        product = db.products.find_one({"_id": ObjectId(product_id)})
        if not product or product.get('quantity', 0) < quantity:
            flash("Invalid product or insufficient stock.", "error")
            return redirect(url_for('sales_tracking'))

        # 🔧 FIX: LOYALTY POINTS LOGIC
        final_customer_name = customer_name_input.strip() if customer_name_input else "Walk-in Customer"
        
        # If customer name provided, update their loyalty points
        if customer_name_input and customer_name_input.strip():
            # Find or create customer
            customer = db.customers.find_one({
                "name": {"$regex": f"^{final_customer_name}$", "$options": "i"}
            })
            
            if customer:
                # Add 1 point per item purchased
                current_points = customer.get('loyalty_points', 0)
                new_points = current_points + quantity
                
                # Update customer's loyalty points
                db.customers.update_one(
                    {'_id': customer['_id']},
                    {'$set': {'loyalty_points': new_points}}
                )
                
                # Check if they earned a free item
                if new_points >= 10:
                    flash(f'🎉 {final_customer_name} earned a FREE ITEM! ({new_points} points)', 'success')
                else:
                    flash(f'✓ Sale recorded! {final_customer_name} now has {new_points} loyalty points.', 'success')
            else:
                # Customer not in database, just record sale
                flash(f'Sale recorded! Add {final_customer_name} to customer list to track loyalty points.', 'info')
        else:
            flash("Sale recorded for walk-in customer!", "success")

        # Record Sale in database
        db.sales.insert_one({
            "product_id": ObjectId(product_id),
            "product_name": product['product_name'],
            "supplier_name": product.get('supplier_name', 'N/A'),
            "quantity": quantity,
            "price": price,
            "total": round(quantity * price, 2),
            "customer_name": final_customer_name,
            "sold_by": session.get('email'),
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })

        # Update inventory
        db.products.update_one({"_id": ObjectId(product_id)}, {"$inc": {"quantity": -quantity}})
        
        return redirect(url_for('sales_tracking'))

    # --- GET REQUEST (VIEWING THE PAGE) ---
    # (Rest of the code stays the same...)
    sales = list(db.sales.find().sort("date", -1))

    product_stats = {}
    for item in inventory_items:
        p_name = item.get('product_name', 'Unknown')
        if p_name not in product_stats:
            product_stats[p_name] = {'name': p_name, 'qty': 0, 'total': 0.0, 'stock': 0}
        product_stats[p_name]['stock'] += item.get('quantity', 0)

    for sale in sales:
        p_name = sale.get('product_name', 'Unknown')
        if p_name not in product_stats:
            product_stats[p_name] = {'name': p_name, 'qty': 0, 'total': 0.0, 'stock': 0}
        product_stats[p_name]['qty'] += int(sale.get('quantity', 0))
        product_stats[p_name]['total'] += float(sale.get('total', 0.0))

    total_unique = len(product_stats)
    if total_unique > 0:
        avg_qty = sum(p['qty'] for p in product_stats.values()) / total_unique
        avg_total = sum(p['total'] for p in product_stats.values()) / total_unique
    else:
        avg_qty = 0
        avg_total = 0

    mix_data = []
    for p in product_stats.values():
        is_high_qty = p['qty'] >= avg_qty
        is_high_total = p['total'] >= avg_total
        
        if is_high_total and is_high_qty:
            p['category'], p['class_name'] = "Top Amount - Top Quantity", "cat-top-top"
        elif is_high_total and not is_high_qty:
            p['category'], p['class_name'] = "Top Amount - Less Quantity", "cat-top-less"
        elif not is_high_total and is_high_qty:
            p['category'], p['class_name'] = "Less Amount - Top Quantity", "cat-less-top"
        else:
            p['category'], p['class_name'] = "Less Amount - Less Quantity", "cat-less-less"
        mix_data.append(p)

    mix_data.sort(key=lambda x: x['total'], reverse=True)

    return render_template(
        "sales_tracking.html",
        sales=sales,
        mix_data=mix_data,
        avg_qty=avg_qty,
        avg_total=avg_total,
        inventory_items=inventory_items,
        customers=customers_list
    )

@app.route('/sales/<id>/edit', methods=['POST'])
@login_required
@role_required(['Admin', 'Sales Associate'])
def edit_sale(id):
    try:
        new_quantity = int(request.form.get('quantity'))
        new_price = float(request.form.get('price'))
        new_customer = request.form.get('customer_name')
    except (ValueError, TypeError):
        flash('Invalid quantity or price format.', 'error')
        return redirect(url_for('sales_tracking'))

    sale = db.sales.find_one({'_id': ObjectId(id)})
    if not sale:
        flash('Sale record not found.', 'error')
        return redirect(url_for('sales_tracking'))

    old_quantity = int(sale.get('quantity', 0))
    quantity_diff = new_quantity - old_quantity

    # Use the product_id stored in the sale to find the EXACT inventory item
    product_id = sale.get('product_id')
    
    if quantity_diff != 0:
        if not product_id:
            flash('Error: This sale record is missing a Product ID link.', 'error')
            return redirect(url_for('sales_tracking'))

        product = db.products.find_one({"_id": ObjectId(product_id)})

        if product:
            # Check if we have enough stock if the user is increasing the sale quantity
            if quantity_diff > 0 and product.get('quantity', 0) < quantity_diff:
                flash(f"Cannot increase quantity. Only {product.get('quantity')} in stock for this supplier.", 'error')
                return redirect(url_for('sales_tracking'))

            # Update the specific product by its Unique ID
            db.products.update_one(
                {"_id": ObjectId(product_id)},
                {"$inc": {"quantity": -quantity_diff}}
            )
        else:
            flash('Warning: Original product entry no longer exists in inventory.', 'error')

    new_total = round(new_quantity * new_price, 2)

    db.sales.update_one(
        {'_id': ObjectId(id)},
        {'$set': {
            'quantity': new_quantity,
            'price': new_price,
            'total': new_total,
            'customer_name': new_customer,
            'edited_by': session.get('email'), 
            'edited_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }}
    )
    
    flash('Sale updated successfully and inventory adjusted.', 'success')
    return redirect(url_for('sales_tracking'))

# --- FINANCIAL REPORT ---
@app.route('/financial-report', methods=['GET'])
@login_required
@role_required(['Admin', 'Inventory Manager']) 
def financial_report():
    return render_template('financial_report.html')

@app.route('/api/financial-report')
@login_required
@role_required(['Admin', 'Inventory Manager'])
def api_financial_report():
    start = request.args.get('start')
    end = request.args.get('end')

    match_query = {}
    if start:
        try:
            match_query["$gte"] = datetime.fromisoformat(start)
        except ValueError:
            return jsonify({'error': 'Invalid start date format. Use YYYY-MM-DD.'}), 400

    if end:
        try:
            match_query["$lt"] = datetime.fromisoformat(end) + timedelta(days=1)
        except ValueError:
            return jsonify({'error': 'Invalid end date format. Use YYYY-MM-DD.'}), 400

    sales_pipeline = [
        {
            "$addFields": {
                "parsedDate": {
                    "$dateFromString": {
                        "dateString": "$date",
                        "format": "%Y-%m-%d %H:%M:%S" 
                    }
                }
            }
        }
    ]

    if match_query:
        sales_pipeline.append({"$match": {"parsedDate": match_query}})

    sales_pipeline.append({
        "$group": {
            "_id": None,
            "totalRevenue": {"$sum": "$total"}
        }
    })

    sales_result = list(db.sales.aggregate(sales_pipeline))
    total_revenue = sales_result[0]['totalRevenue'] if sales_result else 0.0

    expenses_pipeline = [
        {
            "$addFields": {
                "parsedDate": {
                    "$dateFromString": {
                        "dateString": "$date",
                        "format": "%Y-%m-%d" 
                    }
                }
            }
        }
    ]

    if match_query:
        expenses_pipeline.append({"$match": {"parsedDate": match_query}})

    expenses_pipeline.append({
        "$group": {
            "_id": None,
            "totalExpenses": {"$sum": "$amount"}
        }
    })

    expenses_result = list(db.expenses.aggregate(expenses_pipeline))
    total_expenses = expenses_result[0]['totalExpenses'] if expenses_result else 0.0

    net_profit = total_revenue - total_expenses
    
    margin = 0
    if total_revenue > 0:
        margin = (net_profit / total_revenue) * 100

    return jsonify({
        'revenue': total_revenue,
        'cogs': total_expenses,
        'profit': net_profit,
        'margin': margin
    })

# --- SETTINGS ---
@app.route('/settings', methods=['GET'])
@login_required
def settings():
    user_id = session['user_id']
    try:
        user = db.users.find_one({'_id': ObjectId(user_id)})
    except Exception as e:
        flash('Session error. Please log in again.', 'error')
        session.clear()
        return redirect(url_for('auth'))

    if not user:
        flash('User not found. Please log in again.', 'error')
        session.clear()
        return redirect(url_for('auth'))
    
    # --- FETCH AUTHORIZED EMPLOYEES (WHITELIST) ---
    authorized_employees = list(db.employees.find())
    
    # Check registration status
    for emp in authorized_employees:
        user_exists = db.users.find_one({'email': emp['email']})
        emp['is_registered'] = True if user_exists else False
        
    collaborators = list(db.collaborations.find({'owner_id': ObjectId(user_id)}))
    
    return render_template('settings.html',
                           current_user_first_name=user.get('first_name', ''),
                           current_user_last_name=user.get('last_name', ''),
                           current_user_email=user.get('email', ''),
                           current_user_created_at=user.get('created_at', 'N/A'),
                           collaborators=collaborators,
                           authorized_employees=authorized_employees) # Passed the list!

# --- SETTINGS: EMPLOYEE MANAGEMENT ROUTES ---

@app.route('/settings/employees', methods=['POST'])
@login_required
@role_required(['Admin']) # FIXED: Access restricted to Admin only
def add_authorized_employee():
    email = request.form.get('email')
    role = request.form.get('role')
    
    if not email or not role:
        flash('Email and Role are required', 'error')
        return redirect(url_for('settings'))

    if db.employees.find_one({'email': email}):
        flash('This email is already authorized.', 'error')
        return redirect(url_for('settings'))

    db.employees.insert_one({
        'email': email,
        'role': role,
        'added_by': session.get('email'),
        'added_at': datetime.utcnow()
    })
    flash(f'Success! {email} is now authorized to register as {role}.', 'success')
    return redirect(url_for('settings'))

@app.route('/settings/employees/<id>/delete', methods=['POST'])
@login_required
@role_required(['Admin'])
def remove_authorized_employee(id):
    """
    🔒 BUG FIX: Remove employee from authorization list AND delete their user account
    This prevents deactivated employees from logging in.
    """
    try:
        # Step 1: Get the employee record first
        employee = db.employees.find_one({'_id': ObjectId(id)})
        
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('settings'))
        
        employee_email = employee.get('email')
        
        # Step 2: Remove from employees (authorization whitelist)
        db.employees.delete_one({'_id': ObjectId(id)})
        
        # Step 3: Delete their actual user account (THIS IS THE FIX!)
        user_result = db.users.delete_one({'email': employee_email})
        
        # Step 4: Log them out if they're currently logged in
        # (In case they're the one being removed)
        if session.get('email') == employee_email:
            session.clear()
            flash('Your account has been deactivated.', 'warning')
            return redirect(url_for('auth'))
        
        # Step 5: Success message
        if user_result.deleted_count > 0:
            flash(f'✓ {employee_email} removed and account deactivated successfully.', 'success')
        else:
            flash(f'✓ {employee_email} removed from authorization list.', 'info')
        
    except Exception as e:
        flash(f'Error removing employee: {str(e)}', 'error')
    
    return redirect(url_for('settings'))

@app.route('/change-password', methods=['POST'])
@login_required
def change_password():
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not current_password or not new_password or not confirm_password:
        flash('All password fields are required', 'error')
        return redirect(url_for('settings'))
    
    if new_password != confirm_password:
        flash('New passwords do not match', 'error')
        return redirect(url_for('settings'))
    
    if len(new_password) < 6:
        flash('Password must be at least 6 characters', 'error')
        return redirect(url_for('settings'))
    
    user = db.users.find_one({'_id': ObjectId(session['user_id'])})
    if not user or not check_password_hash(user['password'], current_password):
        flash('Current password is incorrect', 'error')
        return redirect(url_for('settings'))
    
    db.users.update_one(
        {'_id': ObjectId(session['user_id'])},
        {'$set': {'password': generate_password_hash(new_password)}}
    )
    flash('Password changed successfully', 'success')
    return redirect(url_for('settings'))

# --- COLLABORATION MANAGEMENT (ADMIN ONLY) ---

@app.route('/add-collaboration', methods=['POST'])
@login_required
@role_required(['Admin']) # <--- LOCKED TO ADMIN ONLY
def add_collaboration():
    collaborator_email = request.form.get('collaborator_email', '').strip()
    role = request.form.get('role')
    owner_id = ObjectId(session['user_id'])
    
    if not collaborator_email or not role:
        flash('Email and role are required', 'error')
        return redirect(url_for('settings'))
    
    if collaborator_email == session.get('email'):
        flash('You cannot add yourself as a collaborator.', 'error')
        return redirect(url_for('settings'))

    collaborator = db.users.find_one({'email': collaborator_email})
    if not collaborator:
        flash('User with that email not found in the system', 'error')
        return redirect(url_for('settings'))
    
    existing = db.collaborations.find_one({
        'owner_id': owner_id,
        'collaborator_id': collaborator['_id']
    })
    if existing:
        flash('This user is already a collaborator', 'error')
        return redirect(url_for('settings'))
    
    db.collaborations.insert_one({
        'owner_id': owner_id,
        'collaborator_id': collaborator['_id'],
        'email': collaborator_email,
        'role': role,
        'status': 'pending',
        'created_at': datetime.utcnow()
    })
    flash(f'Collaboration request created for {collaborator_email}', 'success')
    return redirect(url_for('settings'))

@app.route('/remove-collaboration/<collab_id>', methods=['POST'])
@login_required
@role_required(['Admin']) # <--- LOCKED TO ADMIN ONLY
def remove_collaboration(collab_id):
    try:
        collab_object_id = ObjectId(collab_id)
    except Exception:
        flash('Invalid collaboration ID', 'error')
        return redirect(url_for('settings'))

    result = db.collaborations.delete_one({
        '_id': collab_object_id,
        'owner_id': ObjectId(session['user_id'])
    })
    
    if result.deleted_count > 0:
        flash('Collaborator removed successfully', 'success')
    else:
        flash('Collaborator not found or you are not the owner', 'error')
        
    return redirect(url_for('settings'))

# --- EXPENSE MANAGEMENT ---
@app.route('/expenses', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def expenses():
    if request.method == 'POST':
        description = request.form.get('description')
        category = request.form.get('category') 
        amount = request.form.get('amount')
        date_str = request.form.get('date') 

        try:
            amount = float(amount)
        except ValueError:
            flash('Invalid amount', 'error')
            return redirect(url_for('expenses'))

        db.expenses.insert_one({
            'description': description,
            'category': category,
            'amount': amount,
            'date': date_str,  
            'recorded_by': session.get('email'),
            'created_at': datetime.utcnow()
        })
        flash('Expense recorded successfully', 'success')
        return redirect(url_for('expenses'))

    all_expenses = list(db.expenses.find().sort('date', -1))
    return render_template('expenses.html', expenses=all_expenses)

# --- SUPPLIER MANAGEMENT ---
@app.route('/suppliers', methods=['GET', 'POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def supplier_management():
    if request.method == 'POST':
        supplier_name = request.form.get('supplier_name')
        contact_number = request.form.get('contact_number')
        address = request.form.get('address')

        if not supplier_name:
            flash('Supplier Name is required', 'error')
            return redirect(url_for('supplier_management'))

        existing = db.suppliers.find_one({"supplier_name": {"$regex": f"^{supplier_name}$", "$options": "i"}})
        if existing:
            flash(f'Supplier "{supplier_name}" already exists!', 'error')
            return redirect(url_for('supplier_management'))

        db.suppliers.insert_one({
            'supplier_name': supplier_name,
            'contact_number': contact_number,
            'address': address,
            'created_at': datetime.utcnow()
        })
        flash('Supplier added successfully', 'success')
        return redirect(url_for('supplier_management'))

    suppliers = list(db.suppliers.find().sort("supplier_name", 1))
    return render_template('suppliers.html', suppliers=suppliers)

@app.route('/suppliers/<id>/edit', methods=['POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def edit_supplier(id):
    supplier_name = request.form.get('supplier_name')
    contact_number = request.form.get('contact_number')
    address = request.form.get('address')

    if not supplier_name:
        flash('Supplier Name is required', 'error')
        return redirect(url_for('supplier_management'))

    db.suppliers.update_one(
        {'_id': ObjectId(id)},
        {'$set': {
            'supplier_name': supplier_name,
            'contact_number': contact_number,
            'address': address
        }}
    )
    flash('Supplier updated', 'success')
    return redirect(url_for('supplier_management'))

@app.route('/suppliers/<id>/delete', methods=['POST'])
@login_required
@role_required(['Admin', 'Inventory Manager'])
def delete_supplier(id):
    db.suppliers.delete_one({'_id': ObjectId(id)})
    flash('Supplier deleted', 'info')
    return redirect(url_for('supplier_management'))


# --- EMERGENCY SETUP: RUN THIS IF DATABASE IS WIPED ---
@app.route('/initialize-admin')
def initialize_admin():
    # 1. Define the Master Admin (YOU)
    admin_email = "20230028581@my.admin.ph" 
    
    # 2. Check if the whitelist is empty or if admin is missing
    if db.employees.find_one({'email': admin_email}):
        return f"System is safe. Admin {admin_email} is already authorized."

    # 3. Force-Insert the Admin into the whitelist
    db.employees.insert_one({
        'email': admin_email,
        'role': 'Admin',
        'added_by': 'SYSTEM_RECOVERY',
        'added_at': datetime.utcnow()
    })
    
    return f"RECOVERY SUCCESS! {admin_email} has been re-authorized. Go to /auth and Sign Up now!"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)