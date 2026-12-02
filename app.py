import re
import random
from datetime import datetime
from flask import Flask, request, jsonify, render_template
from database import get_db_connection, init_db

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = 'toll-plaza-simple-key'

PLAZA_NAME = "National Express Tollway Plaza"
LANE_ID = "Lane 01 (Automated FASTag)"
CAR_NO_PATTERN = re.compile(r'^[A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{4}$')


def is_valid_car_no(car_no: str) -> bool:
    return bool(CAR_NO_PATTERN.fullmatch(car_no))


def generate_txn_id():
    return f"TXN{datetime.now().strftime('%y%m%d%H%M%S')}{random.randint(10, 99)}"


# Ensure DB tables exist
init_db()


@app.route('/')
def index():
    return render_template('index.html', plaza_name=PLAZA_NAME, lane_id=LANE_ID)


# -------------------------------------------------------------
# 1. VEHICLE ARRIVAL LOOKUP (Read-only on full car number)
# -------------------------------------------------------------
@app.route('/api/vehicles/lookup/<car_no>', methods=['GET'])
def lookup_vehicle(car_no):
    query = (car_no or '').strip().upper()
    if not is_valid_car_no(query):
        return jsonify({
            'success': False,
            'status': 'INVALID_FORMAT',
            'message': 'Invalid car number format. Use XX00XX0000 (e.g. WB02AK1234).'
        }), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT v.vehicle_no, v.fastag_id, v.vehicle_type, v.balance, COALESCE(r.rate, 0.0) as rate
        FROM vehicles v
        LEFT JOIN toll_rates r ON v.vehicle_type = r.vehicle_type
        WHERE UPPER(v.vehicle_no) = ?
    ''', (query,))
    vehicle = cursor.fetchone()
    conn.close()

    if not vehicle:
        return jsonify({
            'success': True,
            'found': False,
            'vehicle_no': query,
            'message': 'No record found for this car number.'
        })

    toll_rate = float(vehicle['rate'])
    balance = float(vehicle['balance'])
    return jsonify({
        'success': True,
        'found': True,
        'vehicle_no': vehicle['vehicle_no'],
        'fastag_id': vehicle['fastag_id'],
        'vehicle_type': vehicle['vehicle_type'],
        'balance': balance,
        'toll_amount': toll_rate,
        'sufficient': balance >= toll_rate
    })


# -------------------------------------------------------------
# 2. PROCESS VEHICLE & FASTAG TOLL
# -------------------------------------------------------------
@app.route('/api/scan', methods=['POST'])
def scan_vehicle():
    data = request.get_json() or {}
    query = (data.get('identifier') or '').strip().upper()

    if not query:
        return jsonify({
            'success': False,
            'status': 'NO_INPUT',
            'message': 'Please enter a valid car number (XX00XX0000).'
        }), 400

    if not is_valid_car_no(query):
        return jsonify({
            'success': False,
            'status': 'INVALID_FORMAT',
            'message': 'Invalid car number format. Use XX00XX0000 (e.g. WB02AK1234).'
        }), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT v.*, r.rate
        FROM vehicles v
        LEFT JOIN toll_rates r ON v.vehicle_type = r.vehicle_type
        WHERE UPPER(v.vehicle_no) = ?
    ''', (query,))
    vehicle = cursor.fetchone()

    # Case A: Vehicle Not in System -> Fallback to Cash/Card
    if not vehicle:
        cursor.execute('SELECT rate FROM toll_rates WHERE vehicle_type = ?', ('Car / Jeep / Van',))
        rate_row = cursor.fetchone()
        fallback_rate = float(rate_row['rate']) if rate_row else 85.0
        conn.close()
        return jsonify({
            'success': False,
            'status': 'UNREGISTERED',
            'vehicle_no': query,
            'vehicle_type': 'Car / Jeep / Van',
            'toll_amount': fallback_rate,
            'gate_status': 'CLOSED',
            'message': f'No FASTag record found for "{query}". Please use Cash / Card payment.',
            'allow_cash': True
        })

    toll_amount = float(vehicle['rate'] if vehicle['rate'] is not None else 0.0)

    # Case B: Zero Toll (Exempt)
    if toll_amount == 0.0:
        txn_id = generate_txn_id()
        cursor.execute('''
            INSERT INTO transactions (txn_id, vehicle_no, vehicle_type, amount, payment_method, status, gate_status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (txn_id, vehicle['vehicle_no'], vehicle['vehicle_type'], 0.0, 'Toll Exempt', 'SUCCESS', 'OPEN'))
        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'status': 'EXEMPT',
            'vehicle_no': vehicle['vehicle_no'],
            'vehicle_type': vehicle['vehicle_type'],
            'balance': float(vehicle['balance']),
            'toll_amount': 0.0,
            'gate_status': 'OPEN',
            'message': f"{vehicle['vehicle_type']} is Toll Exempt. Gate OPENED.",
            'receipt': {
                'txn_id': txn_id,
                'vehicle_no': vehicle['vehicle_no'],
                'vehicle_type': vehicle['vehicle_type'],
                'amount': 0.0,
                'payment_method': 'Toll Exempt',
                'timestamp': datetime.now().strftime('%d-%b-%Y %I:%M:%S %p'),
                'plaza_name': PLAZA_NAME,
                'lane_id': LANE_ID
            }
        })

    # Case C: Sufficient Balance -> Auto-Debit FASTag
    current_balance = float(vehicle['balance'])
    if current_balance >= toll_amount:
        new_balance = round(current_balance - toll_amount, 2)
        txn_id = generate_txn_id()

        cursor.execute('UPDATE vehicles SET balance = ? WHERE vehicle_no = ?', (new_balance, vehicle['vehicle_no']))
        cursor.execute('''
            INSERT INTO transactions (txn_id, vehicle_no, vehicle_type, amount, payment_method, status, gate_status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (txn_id, vehicle['vehicle_no'], vehicle['vehicle_type'], toll_amount, 'FASTag', 'SUCCESS', 'OPEN'))
        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'status': 'SUCCESS',
            'vehicle_no': vehicle['vehicle_no'],
            'vehicle_type': vehicle['vehicle_type'],
            'toll_amount': toll_amount,
            'previous_balance': current_balance,
            'new_balance': new_balance,
            'gate_status': 'OPEN',
            'message': f"₹{toll_amount:.2f} deducted from FASTag. Remaining balance: ₹{new_balance:.2f}. Gate OPENED.",
            'receipt': {
                'txn_id': txn_id,
                'vehicle_no': vehicle['vehicle_no'],
                'vehicle_type': vehicle['vehicle_type'],
                'amount': toll_amount,
                'payment_method': 'FASTag Auto-Debit',
                'balance_remaining': new_balance,
                'timestamp': datetime.now().strftime('%d-%b-%Y %I:%M:%S %p'),
                'plaza_name': PLAZA_NAME,
                'lane_id': LANE_ID
            }
        })

    # Case D: Insufficient Balance -> Prompt Cash / Card
    conn.close()
    shortfall = round(toll_amount - current_balance, 2)
    return jsonify({
        'success': False,
        'status': 'LOW_BALANCE',
        'vehicle_no': vehicle['vehicle_no'],
        'vehicle_type': vehicle['vehicle_type'],
        'toll_amount': toll_amount,
        'current_balance': current_balance,
        'shortfall': shortfall,
        'gate_status': 'CLOSED',
        'message': f"Insufficient FASTag balance (Available: ₹{current_balance:.2f}, Required: ₹{toll_amount:.2f}). Use Cash / Card payment.",
        'allow_cash': True
    })


# -------------------------------------------------------------
# 3. CASH / CARD PAYMENT
# -------------------------------------------------------------
@app.route('/api/pay-cash', methods=['POST'])
def pay_cash():
    data = request.get_json() or {}
    vehicle_no = (data.get('vehicle_no') or '').strip().upper()
    vehicle_type = (data.get('vehicle_type') or 'Car / Jeep / Van').strip()
    payment_method = (data.get('payment_method') or 'Cash').strip()
    if payment_method not in ('Cash', 'Card', 'Cash / Card'):
        payment_method = 'Cash'

    if not is_valid_car_no(vehicle_no):
        return jsonify({
            'success': False,
            'message': 'Invalid car number format. Use XX00XX0000 (e.g. WB02AK1234).'
        }), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    if 'amount' in data and data['amount'] is not None:
        try:
            amount = round(float(data['amount']), 2)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({'success': False, 'message': 'Invalid toll amount.'}), 400
    else:
        cursor.execute('SELECT rate FROM toll_rates WHERE vehicle_type = ?', (vehicle_type,))
        row = cursor.fetchone()
        amount = float(row['rate']) if row else 85.0

    txn_id = generate_txn_id()
    cursor.execute('''
        INSERT INTO transactions (txn_id, vehicle_no, vehicle_type, amount, payment_method, status, gate_status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (txn_id, vehicle_no, vehicle_type, amount, payment_method, 'SUCCESS', 'OPEN'))
    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'status': 'SUCCESS',
        'txn_id': txn_id,
        'vehicle_no': vehicle_no,
        'vehicle_type': vehicle_type,
        'toll_amount': amount,
        'amount': amount,
        'payment_method': payment_method,
        'gate_status': 'OPEN',
        'message': f"{payment_method} payment of ₹{amount:.2f} received. Gate OPENED.",
        'receipt': {
            'txn_id': txn_id,
            'vehicle_no': vehicle_no,
            'vehicle_type': vehicle_type,
            'amount': amount,
            'payment_method': payment_method,
            'timestamp': datetime.now().strftime('%d-%b-%Y %I:%M:%S %p'),
            'plaza_name': PLAZA_NAME,
            'lane_id': LANE_ID
        }
    })


# -------------------------------------------------------------
# 4. TOLL RATES MANAGEMENT (Manual Price Update)
# -------------------------------------------------------------
@app.route('/api/rates', methods=['GET', 'POST'])
def manage_rates():
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'POST':
        data = request.get_json() or {}
        vehicle_type = (data.get('vehicle_type') or '').strip()
        try:
            new_rate = float(data.get('rate'))
        except (TypeError, ValueError):
            conn.close()
            return jsonify({'success': False, 'message': 'Invalid toll price value.'}), 400

        if new_rate < 0:
            conn.close()
            return jsonify({'success': False, 'message': 'Toll price cannot be negative.'}), 400

        cursor.execute('UPDATE toll_rates SET rate = ? WHERE vehicle_type = ?', (round(new_rate, 2), vehicle_type))
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'success': False, 'message': f'Vehicle category "{vehicle_type}" not found.'}), 404

        conn.commit()
        conn.close()
        return jsonify({
            'success': True,
            'message': f'Toll price for {vehicle_type} updated to ₹{new_rate:.2f}.',
            'vehicle_type': vehicle_type,
            'rate': round(new_rate, 2)
        })

    cursor.execute('SELECT vehicle_type, rate FROM toll_rates ORDER BY rate DESC')
    rates = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({'success': True, 'rates': rates})


# -------------------------------------------------------------
# 5. VEHICLE DETAILS, RECHARGE, DELETE & CLEAR ALL
# -------------------------------------------------------------
@app.route('/api/vehicles', methods=['GET', 'POST'])
def manage_vehicles():
    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'POST':
        data = request.get_json() or {}
        vehicle_no = (data.get('vehicle_no') or '').strip().upper()
        vehicle_type = (data.get('vehicle_type') or '').strip()

        if not is_valid_car_no(vehicle_no):
            conn.close()
            return jsonify({'success': False, 'message': 'Invalid car number format. Use XX00XX0000 (e.g. WB02AK1234).'}), 400

        try:
            balance = round(float(data.get('balance', 0.0)), 2)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({'success': False, 'message': 'Invalid FASTag balance amount.'}), 400

        if balance < 0:
            conn.close()
            return jsonify({'success': False, 'message': 'Balance amount cannot be negative.'}), 400

        cursor.execute('SELECT vehicle_type FROM toll_rates WHERE vehicle_type = ?', (vehicle_type,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': 'Please select a valid vehicle category.'}), 400

        cursor.execute('SELECT vehicle_no FROM vehicles WHERE UPPER(vehicle_no) = ?', (vehicle_no,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': f'Vehicle "{vehicle_no}" already exists.'}), 400

        fastag_id = f"FTAG-{random.randint(1000, 9999)}"
        while True:
            cursor.execute('SELECT 1 FROM vehicles WHERE fastag_id = ?', (fastag_id,))
            if not cursor.fetchone():
                break
            fastag_id = f"FTAG-{random.randint(1000, 9999)}"

        cursor.execute('''
            INSERT INTO vehicles (vehicle_no, fastag_id, vehicle_type, balance)
            VALUES (?, ?, ?, ?)
        ''', (vehicle_no, fastag_id, vehicle_type, balance))
        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'message': f'Vehicle {vehicle_no} ({vehicle_type}) added with ₹{balance:.2f} balance.',
            'vehicle': {
                'vehicle_no': vehicle_no,
                'fastag_id': fastag_id,
                'vehicle_type': vehicle_type,
                'balance': balance
            }
        })

    cursor.execute('''
        SELECT v.vehicle_no, v.fastag_id, v.vehicle_type, v.balance, COALESCE(r.rate, 0.0) as toll_rate
        FROM vehicles v
        LEFT JOIN toll_rates r ON v.vehicle_type = r.vehicle_type
        ORDER BY v.vehicle_no ASC
    ''')
    vehicles = [dict(v) for v in cursor.fetchall()]
    conn.close()
    return jsonify({'success': True, 'vehicles': vehicles})


@app.route('/api/vehicles/<vehicle_no>', methods=['DELETE'])
def delete_vehicle(vehicle_no):
    target = (vehicle_no or '').strip().upper()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM vehicles WHERE UPPER(vehicle_no) = ?', (target,))
    if cursor.rowcount == 0:
        conn.close()
        return jsonify({'success': False, 'message': f'Vehicle "{target}" not found.'}), 404
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': f'Vehicle {target} deleted.'})


@app.route('/api/vehicles/clear', methods=['POST'])
def clear_all_vehicles():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM vehicles')
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'All vehicle details cleared.'})


@app.route('/api/vehicles/recharge', methods=['POST'])
def recharge_vehicle():
    data = request.get_json() or {}
    vehicle_no = (data.get('vehicle_no') or '').strip().upper()

    if not is_valid_car_no(vehicle_no):
        return jsonify({'success': False, 'message': 'Invalid car number format. Use XX00XX0000.'}), 400

    try:
        amount = round(float(data.get('amount', 0.0)), 2)
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Invalid recharge amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Recharge amount must be greater than ₹0.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM vehicles WHERE UPPER(vehicle_no) = ?', (vehicle_no,))
    vehicle = cursor.fetchone()
    if not vehicle:
        conn.close()
        return jsonify({'success': False, 'message': f'Vehicle "{vehicle_no}" not found.'}), 404

    new_balance = round(float(vehicle['balance']) + amount, 2)
    cursor.execute('UPDATE vehicles SET balance = ? WHERE vehicle_no = ?', (new_balance, vehicle['vehicle_no']))
    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'message': f'Recharged {vehicle["vehicle_no"]} by ₹{amount:.2f}. New balance: ₹{new_balance:.2f}.',
        'vehicle_no': vehicle['vehicle_no'],
        'new_balance': new_balance
    })


# -------------------------------------------------------------
# 6. TRANSACTIONS & RESET
# -------------------------------------------------------------
@app.route('/api/transactions')
def get_transactions():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM transactions ORDER BY id DESC LIMIT 50')
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({'success': True, 'transactions': rows})


@app.route('/api/transactions/<int:row_id>', methods=['DELETE'])
def delete_transaction(row_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM transactions WHERE id = ?', (row_id,))
    if cursor.rowcount == 0:
        conn.close()
        return jsonify({'success': False, 'message': 'Transaction log not found.'}), 404
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Transaction log deleted.'})


@app.route('/api/clear-history', methods=['POST'])
def clear_history():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM transactions')
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'All transaction logs cleared.'})


@app.route('/api/reset-data', methods=['POST'])
def reset_data():
    init_db(force_reseed=True)
    return jsonify({'success': True, 'message': 'All sample vehicle balances, toll prices, and data reset to initial state.'})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=True)
