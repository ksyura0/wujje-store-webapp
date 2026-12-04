# ============================================================
# PART 2A & 2B: API ENDPOINTS FOR TON RATES & FULL DATA SYNC
# ============================================================
# Добавь эти эндпоинты в /opt/bot/api_server.py
# ============================================================

from ton_rate_fetcher import get_ton_fetcher
import sqlite3
from datetime import datetime

# ============================================================
# ENDPOINT 1: Get current TON rate
# ============================================================

@app.route('/api/ton_rate', methods=['GET', 'POST'])
def get_ton_rate():
    """
    Get current TON/RUB rate with safety spread.

    Response: {
        'ok': bool,
        'rate': float,           # Rate with spread applied
        'rate_raw': float,       # Rate without spread
        'spread_percent': float,
        'last_update': datetime,
        'cache_age_sec': float
    }
    """
    try:
        fetcher = get_ton_fetcher()
        rate = fetcher.get_current_rate()

        if not rate:
            # Return last valid rate if current is stale
            rate = fetcher.last_valid_rate or 84

        info = fetcher.get_rate_info()

        return jsonify({
            'ok': True,
            'rate': rate,
            'rate_raw': info.get('rate'),
            'spread_percent': info.get('spread_percent'),
            'last_update': info.get('last_update'),
            'cache_age_sec': info.get('cache_age_sec'),
            'fallback': fetcher.current_rate is None
        })

    except Exception as e:
        logger.error(f"Error in get_ton_rate: {e}")
        return jsonify({
            'ok': False,
            'rate': 84,  # Fallback rate
            'error': str(e)
        }), 500


# ============================================================
# ENDPOINT 2: Unified data sync (balance, orders, referral, etc)
# ============================================================

@app.route('/api/sync_all', methods=['POST'])
def sync_all_data():
    """
    PART 2: Unified sync endpoint for profile + orders + balance + referral + TON rate

    Request: { 'initData': '<telegram_init_data>' }

    Response: {
        'ok': bool,
        'user_id': int,
        'rub_balance': float,
        'orders': [...],
        'referral_info': {...},
        'ton_rate': float,
        'ton_rate_info': {...},
        'applied_promo': {...},
        'timestamp': datetime
    }
    """
    try:
        data = request.get_json()
        init_data = data.get('initData', '')

        if not init_data:
            return jsonify({'ok': False, 'error': 'Missing initData'}), 400

        # TODO: Validate Telegram initData signature here
        # For now, extract user_id from initData
        user_id = extract_user_id_from_init_data(init_data)
        if not user_id:
            return jsonify({'ok': False, 'error': 'Invalid initData'}), 401

        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.row_factory = sqlite3.Row

        # Get user balance
        cursor = conn.execute('SELECT rub_balance FROM users WHERE user_id = ?', (user_id,))
        user = cursor.fetchone()
        rub_balance = user['rub_balance'] if user else 0

        # Get user orders (last 50)
        cursor = conn.execute(
            '''SELECT order_id, item_type, rub, ton, status, delivery_status,
                      created_at, updated_at
               FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 50''',
            (user_id,)
        )
        orders = [dict(row) for row in cursor.fetchall()]

        # Get referral info
        cursor = conn.execute(
            'SELECT referral_balance, referral_count FROM users WHERE user_id = ?',
            (user_id,)
        )
        referral_row = cursor.fetchone()
        referral_info = {
            'balance': referral_row['referral_balance'] if referral_row else 0,
            'count': referral_row['referral_count'] if referral_row else 0
        }

        # Get applied promos
        cursor = conn.execute(
            'SELECT promo_code, discount_percent, redeemed_at FROM promo_redemptions WHERE user_id = ?',
            (user_id,)
        )
        applied_promos = [dict(row) for row in cursor.fetchall()]

        conn.close()

        # Get TON rate
        fetcher = get_ton_fetcher()
        ton_rate = fetcher.get_current_rate() or fetcher.last_valid_rate or 84
        ton_rate_info = fetcher.get_rate_info()

        # Update sync state
        try:
            conn = sqlite3.connect(DB_PATH, timeout=5.0)
            conn.execute(
                '''INSERT OR REPLACE INTO user_sync_state
                   (user_id, last_sync, last_balance_sync, last_orders_sync, last_referral_sync)
                   VALUES (?, ?, ?, ?, ?)''',
                (user_id, datetime.now().isoformat(), datetime.now().isoformat(),
                 datetime.now().isoformat(), datetime.now().isoformat())
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Failed to update sync state: {e}")

        return jsonify({
            'ok': True,
            'user_id': user_id,
            'rub_balance': rub_balance,
            'orders': orders,
            'referral_info': referral_info,
            'applied_promos': applied_promos,
            'ton_rate': ton_rate,
            'ton_rate_info': ton_rate_info,
            'timestamp': datetime.now().isoformat()
        })

    except Exception as e:
        logger.error(f"Error in sync_all_data: {e}", exc_info=True)
        return jsonify({'ok': False, 'error': str(e)}), 500


# ============================================================
# ENDPOINT 3: Validate TON price at checkout
# ============================================================

@app.route('/api/validate_ton_price', methods=['POST'])
def validate_ton_price():
    """
    Validate that TON price hasn't changed significantly since client quote.
    Prevents user from paying old price if TON crashed/pumped.

    Request: {
        'initData': str,
        'amount_rub': float,
        'client_quoted_ton': float,
        'max_variance_percent': float (default 5%)
    }

    Response: {
        'ok': bool,
        'valid': bool,
        'current_ton_amount': float,
        'variance_percent': float,
        'server_rate': float
    }
    """
    try:
        data = request.get_json()
        amount_rub = data.get('amount_rub', 0)
        client_quoted_ton = data.get('client_quoted_ton', 0)
        max_variance = data.get('max_variance_percent', 5)

        fetcher = get_ton_fetcher()
        server_rate = fetcher.get_current_rate() or fetcher.last_valid_rate or 84

        # Calculate what server thinks the amount should be
        server_ton_amount = amount_rub / server_rate if server_rate > 0 else 0

        # Calculate variance
        variance = abs(server_ton_amount - client_quoted_ton) / client_quoted_ton * 100 if client_quoted_ton > 0 else 0

        valid = variance <= max_variance

        logger.info(f"Price validation: client={client_quoted_ton} TON, server={server_ton_amount} TON, variance={variance}%")

        return jsonify({
            'ok': True,
            'valid': valid,
            'current_ton_amount': server_ton_amount,
            'variance_percent': variance,
            'server_rate': server_rate
        })

    except Exception as e:
        logger.error(f"Error in validate_ton_price: {e}")
        return jsonify({'ok': False, 'error': str(e)}), 500


# ============================================================
# HELPER: Extract user_id from initData
# ============================================================

def extract_user_id_from_init_data(init_data: str) -> int:
    """
    Parse Telegram WebApp initData to extract user_id.
    Format: "query_id=...&user=%7B%22id%22%3A123456%7D&..."

    Returns: user_id (int) or None if invalid
    """
    try:
        import urllib.parse
        import json

        params = urllib.parse.parse_qs(init_data)
        user_data = params.get('user', [None])[0]

        if user_data:
            user_obj = json.loads(urllib.parse.unquote(user_data))
            return user_obj.get('id')

        return None
    except Exception as e:
        logger.warning(f"Failed to extract user_id from initData: {e}")
        return None


# ============================================================
# INTEGRATION INSTRUCTIONS
# ============================================================
"""
1. ADD AT TOP OF api_server.py (after imports):
   from ton_rate_fetcher import get_ton_fetcher, init_ton_fetcher, stop_ton_fetcher

2. IN app startup (before app.run()):
   @app.before_first_request
   async def startup():
       await init_ton_fetcher()

3. IN app shutdown:
   @app.teardown_appcontext
   def shutdown(exception=None):
       stop_ton_fetcher()

4. IN /api/pay_balance ENDPOINT - add price validation:
   # Validate TON amount hasn't changed drastically
   fetcher = get_ton_fetcher()
   server_rate = fetcher.get_current_rate() or 84
   server_ton = amount_rub / server_rate

   # If client sent ton amount, check variance
   if client_quoted_ton and abs(server_ton - client_quoted_ton) / client_quoted_ton > 0.05:
       return {'ok': False, 'error': 'TON rate changed too much, please refresh'}

5. REPLACE hardcoded TON_RATE_RUB = 84 with:
   fetcher = get_ton_fetcher()
   ton_rate = fetcher.get_current_rate() or 84
"""
