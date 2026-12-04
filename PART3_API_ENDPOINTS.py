"""
PART 3: API Endpoints for Wujje Store - Recipients & Order Details
Add these endpoints to your Flask/FastAPI server (api_server.py in /opt/bot/)
"""

import sqlite3
from datetime import datetime
from flask import request, jsonify

# Database path (adjust to your setup)
DB_PATH = '/opt/bot/wujje.db'

def get_db_connection():
    """Get SQLite connection with row factory"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ======================================================================
# ENDPOINT: Save frequent recipient
# POST /api/recipients/save
# ======================================================================
@app.route('/api/recipients/save', methods=['POST'])
def save_recipient():
    """
    Save or update a frequent recipient for a user.

    Request body:
    {
      "user_id": 123456,
      "username": "@durov",
      "recipient_type": "telegram",  # or "steam", "other"
      "display_name": "Pavel Durov",
      "avatar": "PD"
    }
    """
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        username = data.get('username')
        recipient_type = data.get('recipient_type', 'telegram')
        display_name = data.get('display_name', username)
        avatar = data.get('avatar', username[:2].upper() if username else '??')

        if not user_id or not username:
            return jsonify({'error': 'user_id and username are required'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if recipient already exists
        cursor.execute('''
            SELECT id, use_count FROM frequent_recipients
            WHERE user_id = ? AND username = ? AND recipient_type = ?
        ''', (user_id, username, recipient_type))

        existing = cursor.fetchone()

        if existing:
            # Update existing recipient
            cursor.execute('''
                UPDATE frequent_recipients
                SET use_count = use_count + 1,
                    last_used_at = ?,
                    display_name = ?,
                    avatar = ?
                WHERE id = ?
            ''', (datetime.now().isoformat(), display_name, avatar, existing['id']))
        else:
            # Insert new recipient
            cursor.execute('''
                INSERT INTO frequent_recipients
                (user_id, username, recipient_type, display_name, avatar, use_count, last_used_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
            ''', (user_id, username, recipient_type, display_name, avatar, datetime.now().isoformat()))

        conn.commit()
        conn.close()

        return jsonify({'success': True, 'message': 'Recipient saved'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ======================================================================
# ENDPOINT: Get frequent recipients
# GET /api/recipients/list?user_id=123456&limit=10
# ======================================================================
@app.route('/api/recipients/list', methods=['GET'])
def get_recipients():
    """
    Get list of frequent recipients for a user, sorted by most recent.

    Query params:
    - user_id: int (required)
    - limit: int (default 10)
    """
    try:
        user_id = request.args.get('user_id', type=int)
        limit = request.args.get('limit', 10, type=int)

        if not user_id:
            return jsonify({'error': 'user_id is required'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT username, recipient_type, display_name, avatar, use_count, last_used_at
            FROM frequent_recipients
            WHERE user_id = ?
            ORDER BY last_used_at DESC
            LIMIT ?
        ''', (user_id, limit))

        rows = cursor.fetchall()
        conn.close()

        recipients = [dict(row) for row in rows]
        return jsonify({'recipients': recipients}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ======================================================================
# ENDPOINT: Get order details with delivery info
# GET /api/orders/<order_id>?user_id=123456
# ======================================================================
@app.route('/api/orders/<int:order_id>', methods=['GET'])
def get_order_details(order_id):
    """
    Get detailed order information including delivery status and proof.

    Query params:
    - user_id: int (required for security check)
    """
    try:
        user_id = request.args.get('user_id', type=int)

        if not user_id:
            return jsonify({'error': 'user_id is required'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT id, user_id, item_id, item_label, target, quantity,
                   price_rub, price_ton, payment_method, status,
                   delivery_status, delivery_proof, delivered_at,
                   created_at, paid_at, updated_at
            FROM orders
            WHERE id = ? AND user_id = ?
        ''', (order_id, user_id))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return jsonify({'error': 'Order not found'}), 404

        order = dict(row)
        return jsonify({'order': order}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ======================================================================
# ENDPOINT: Update order delivery status (admin/bot use)
# POST /api/orders/<order_id>/delivery
# ======================================================================
@app.route('/api/orders/<int:order_id>/delivery', methods=['POST'])
def update_order_delivery(order_id):
    """
    Update delivery status and proof for an order.
    Used by admin panel or delivery bot.

    Request body:
    {
      "delivery_status": "delivered",  # 'pending', 'processing', 'delivered', 'failed'
      "delivery_proof": "Code: ABC123XYZ",
      "delivered_at": "2026-12-04T15:30:00"  # optional, auto-set if not provided
    }
    """
    try:
        data = request.get_json()
        delivery_status = data.get('delivery_status')
        delivery_proof = data.get('delivery_proof')
        delivered_at = data.get('delivered_at', datetime.now().isoformat() if delivery_status == 'delivered' else None)

        if not delivery_status:
            return jsonify({'error': 'delivery_status is required'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if order exists
        cursor.execute('SELECT id FROM orders WHERE id = ?', (order_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Order not found'}), 404

        # Update delivery info
        cursor.execute('''
            UPDATE orders
            SET delivery_status = ?,
                delivery_proof = ?,
                delivered_at = ?,
                updated_at = ?
            WHERE id = ?
        ''', (delivery_status, delivery_proof, delivered_at, datetime.now().isoformat(), order_id))

        conn.commit()
        conn.close()

        return jsonify({'success': True, 'message': 'Delivery status updated'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ======================================================================
# ENDPOINT: Get orders with delivery details (enhanced sync)
# GET /api/orders/sync?user_id=123456&limit=50
# ======================================================================
@app.route('/api/orders/sync', methods=['GET'])
def sync_orders_with_delivery():
    """
    Enhanced orders sync endpoint that includes delivery details.
    Replaces or extends existing /api/sync_all endpoint.

    Query params:
    - user_id: int (required)
    - limit: int (default 50)
    """
    try:
        user_id = request.args.get('user_id', type=int)
        limit = request.args.get('limit', 50, type=int)

        if not user_id:
            return jsonify({'error': 'user_id is required'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT id, item_id, item_label, target, quantity,
                   price_rub, price_ton, payment_method, status,
                   delivery_status, delivery_proof, delivered_at,
                   created_at, paid_at, updated_at
            FROM orders
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        ''', (user_id, limit))

        rows = cursor.fetchall()
        conn.close()

        orders = [dict(row) for row in rows]
        return jsonify({'orders': orders}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ======================================================================
# Integration Instructions:
# ======================================================================
"""
1. Add these endpoints to your /opt/bot/api_server.py file
2. Import Flask dependencies: from flask import request, jsonify
3. Apply PART3_BACKEND_MIGRATION.sql to wujje.db:
   $ sqlite3 /opt/bot/wujje.db < PART3_BACKEND_MIGRATION.sql

4. Update existing /api/sync_all endpoint to use sync_orders_with_delivery()
   or call it separately from frontend

5. Test endpoints:
   curl -X POST http://localhost:5000/api/recipients/save \\
     -H "Content-Type: application/json" \\
     -d '{"user_id": 123, "username": "@durov", "recipient_type": "telegram"}'

   curl http://localhost:5000/api/recipients/list?user_id=123

6. For delivery updates (admin panel or bot):
   curl -X POST http://localhost:5000/api/orders/1/delivery \\
     -H "Content-Type: application/json" \\
     -d '{"delivery_status": "delivered", "delivery_proof": "Code: ABC123"}'
"""
