import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'toll_plaza.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(force_reseed=False):
    conn = get_db_connection()
    cursor = conn.cursor()

    if force_reseed:
        cursor.execute("DROP TABLE IF EXISTS toll_rates")
        cursor.execute("DROP TABLE IF EXISTS vehicles")
        cursor.execute("DROP TABLE IF EXISTS transactions")

    # 1. Toll Rates Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS toll_rates (
        vehicle_type TEXT PRIMARY KEY,
        rate REAL NOT NULL
    )
    ''')

    # 2. Vehicles Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS vehicles (
        vehicle_no TEXT PRIMARY KEY,
        fastag_id TEXT UNIQUE NOT NULL,
        vehicle_type TEXT NOT NULL,
        balance REAL NOT NULL DEFAULT 0.0,
        FOREIGN KEY (vehicle_type) REFERENCES toll_rates (vehicle_type)
    )
    ''')

    # 3. Transactions Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        txn_id TEXT UNIQUE NOT NULL,
        vehicle_no TEXT NOT NULL,
        vehicle_type TEXT NOT NULL,
        amount REAL NOT NULL,
        payment_method TEXT NOT NULL,
        status TEXT NOT NULL,
        gate_status TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # Seed Default Rates (Simple 3 classes)
    cursor.execute("SELECT COUNT(*) FROM toll_rates")
    if cursor.fetchone()[0] == 0:
        rates = [
            ('Car / Jeep / Van', 85.0),
            ('Bus / Truck', 280.0),
            ('Two-Wheeler', 0.0)
        ]
        cursor.executemany("INSERT INTO toll_rates (vehicle_type, rate) VALUES (?, ?)", rates)

    # Seed 4 Core Test Vehicles (Strict XX00XX0000 format)
    cursor.execute("SELECT COUNT(*) FROM vehicles")
    if cursor.fetchone()[0] == 0:
        sample_vehicles = [
            ('WB02AK1234', 'FTAG-1001', 'Car / Jeep / Van', 650.0), # Normal Car
            ('WB19TR7890', 'FTAG-1002', 'Bus / Truck', 1200.0),      # Heavy Truck
            ('WB01BK4321', 'FTAG-1003', 'Two-Wheeler', 0.0),         # Two-Wheeler (Toll Exempt)
            ('WB06AB5566', 'FTAG-1004', 'Car / Jeep / Van', 45.0)    # Low Balance
        ]
        cursor.executemany('''
            INSERT INTO vehicles (vehicle_no, fastag_id, vehicle_type, balance)
            VALUES (?, ?, ?, ?)
        ''', sample_vehicles)

    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db(force_reseed=True)
    print("Database re-initialized cleanly at", DB_PATH)
