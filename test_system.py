import unittest
import json
from app import app
from database import init_db


class TestSimpleTollPlaza(unittest.TestCase):

    def setUp(self):
        init_db(force_reseed=True)
        self.client = app.test_client()
        self.client.testing = True

    def test_01_index_page(self):
        """Verify home page loads properly"""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Automated Toll Plaza System', response.data)
        print("✓ Test 1: UI loaded successfully.")

    def test_02_car_number_validation_and_lookup(self):
        """Verify XX00XX0000 format enforcement and live record lookup"""
        bad_res = self.client.get('/api/vehicles/lookup/INVALID123')
        self.assertEqual(bad_res.status_code, 400)

        found_res = self.client.get('/api/vehicles/lookup/WB02AK1234')
        self.assertEqual(found_res.status_code, 200)
        found_data = found_res.get_json()
        self.assertTrue(found_data['found'])
        self.assertEqual(found_data['vehicle_type'], 'Car / Jeep / Van')
        self.assertEqual(found_data['balance'], 650.0)

        missing_res = self.client.get('/api/vehicles/lookup/DL01ZZ0001')
        self.assertEqual(missing_res.status_code, 200)
        self.assertFalse(missing_res.get_json()['found'])
        print("✓ Test 2: Car number format XX00XX0000 & live lookup verified.")

    def test_03_car_fastag_auto_debit(self):
        """Verify Car FASTag auto-debit of Rs 85 and Gate OPEN"""
        payload = {'identifier': 'WB02AK1234'}
        response = self.client.post('/api/scan', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 'SUCCESS')
        self.assertEqual(data['gate_status'], 'OPEN')
        self.assertEqual(data['toll_amount'], 85.0)
        self.assertEqual(data['new_balance'], 565.0)
        print("✓ Test 3: Car auto-debit (Rs 85) & Gate OPEN verified.")

    def test_04_truck_classification(self):
        """Verify Heavy Truck classification and Rs 280 toll"""
        payload = {'identifier': 'WB19TR7890'}
        response = self.client.post('/api/scan', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertEqual(data['vehicle_type'], 'Bus / Truck')
        self.assertEqual(data['toll_amount'], 280.0)
        self.assertEqual(data['gate_status'], 'OPEN')
        print("✓ Test 4: Truck classification & Rs 280 deduction verified.")

    def test_05_two_wheeler_exempt(self):
        """Verify Two-Wheeler is exempted from toll (Rs 0)"""
        payload = {'identifier': 'WB01BK4321'}
        response = self.client.post('/api/scan', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 'EXEMPT')
        self.assertEqual(data['toll_amount'], 0.0)
        self.assertEqual(data['gate_status'], 'OPEN')
        print("✓ Test 5: Two-Wheeler toll exemption verified.")

    def test_06_low_balance_and_cash_card_payment(self):
        """Verify low balance keeps Gate CLOSED and Cash/Card payment opens Gate"""
        scan_res = self.client.post('/api/scan', data=json.dumps({'identifier': 'WB06AB5566'}), content_type='application/json')
        scan_data = scan_res.get_json()
        self.assertFalse(scan_data['success'])
        self.assertEqual(scan_data['status'], 'LOW_BALANCE')
        self.assertEqual(scan_data['gate_status'], 'CLOSED')

        card_res = self.client.post('/api/pay-cash', data=json.dumps({
            'vehicle_no': 'WB06AB5566',
            'amount': 85.0,
            'vehicle_type': 'Car / Jeep / Van',
            'payment_method': 'Card'
        }), content_type='application/json')
        self.assertEqual(card_res.status_code, 200)
        card_data = card_res.get_json()
        self.assertTrue(card_data['success'])
        self.assertEqual(card_data['gate_status'], 'OPEN')
        self.assertEqual(card_data['payment_method'], 'Card')
        print("✓ Test 6: Low balance & Cash/Card payment verified.")

    def test_07_manual_toll_rate_update(self):
        """Verify manually changing toll prices updates subsequent scans"""
        upd_res = self.client.post('/api/rates', data=json.dumps({
            'vehicle_type': 'Car / Jeep / Van',
            'rate': 120.0
        }), content_type='application/json')
        self.assertEqual(upd_res.status_code, 200)
        self.assertTrue(upd_res.get_json()['success'])

        scan_res = self.client.post('/api/scan', data=json.dumps({'identifier': 'WB02AK1234'}), content_type='application/json')
        scan_data = scan_res.get_json()
        self.assertTrue(scan_data['success'])
        self.assertEqual(scan_data['toll_amount'], 120.0)
        print("✓ Test 7: Manual toll price update & dynamic calculation verified.")

    def test_08_vehicle_crud_recharge_and_clear(self):
        """Verify adding, rejecting invalid car no, recharging, deleting one, and clearing all vehicles"""
        bad_add = self.client.post('/api/vehicles', data=json.dumps({
            'vehicle_no': 'WB-10-99',
            'vehicle_type': 'Car / Jeep / Van',
            'balance': 100.0
        }), content_type='application/json')
        self.assertEqual(bad_add.status_code, 400)

        add_res = self.client.post('/api/vehicles', data=json.dumps({
            'vehicle_no': 'WB10XY9999',
            'vehicle_type': 'Car / Jeep / Van',
            'balance': 50.0
        }), content_type='application/json')
        self.assertEqual(add_res.status_code, 200)

        rch_res = self.client.post('/api/vehicles/recharge', data=json.dumps({
            'vehicle_no': 'WB10XY9999',
            'amount': 200.0
        }), content_type='application/json')
        self.assertEqual(rch_res.get_json()['new_balance'], 250.0)

        del_res = self.client.delete('/api/vehicles/WB10XY9999')
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.get_json()['success'])

        clr_res = self.client.post('/api/vehicles/clear')
        self.assertEqual(clr_res.status_code, 200)
        list_res = self.client.get('/api/vehicles').get_json()
        self.assertEqual(len(list_res['vehicles']), 0)
        print("✓ Test 8: Vehicle add, validation, recharge, delete, and clear all verified.")

    def test_09_transaction_delete_and_clear(self):
        """Verify deleting a single transaction log and clearing all history"""
        self.client.post('/api/scan', data=json.dumps({'identifier': 'WB02AK1234'}), content_type='application/json')
        self.client.post('/api/scan', data=json.dumps({'identifier': 'WB19TR7890'}), content_type='application/json')

        txns = self.client.get('/api/transactions').get_json()['transactions']
        self.assertEqual(len(txns), 2)

        del_res = self.client.delete(f"/api/transactions/{txns[0]['id']}")
        self.assertEqual(del_res.status_code, 200)

        txns_after = self.client.get('/api/transactions').get_json()['transactions']
        self.assertEqual(len(txns_after), 1)

        self.client.post('/api/clear-history')
        txns_empty = self.client.get('/api/transactions').get_json()['transactions']
        self.assertEqual(len(txns_empty), 0)
        print("✓ Test 9: Individual log delete and clear history verified.")


if __name__ == '__main__':
    unittest.main()
