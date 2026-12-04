# ============================================================
# PART 1: ATOMIC TRANSACTION HELPERS FOR api_server.py & bot.py
# ============================================================
# Копируй эти функции в api_server.py на VPS (/opt/bot/api_server.py)
# ============================================================

import sqlite3
import os
from datetime import datetime
from typing import Dict, Tuple, Optional
import logging

logger = logging.getLogger(__name__)

DB_PATH = "/opt/bot/wujje.db"  # Adjust path if needed

# ============================================================
# PART 1 FIX 1: SQLite Configuration with WAL & Timeout
# ============================================================

def configure_sqlite():
    """
    Configure SQLite for concurrent access and reliability.
    Call this ONCE at application startup.
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.commit()
        conn.close()
        logger.info("SQLite configured: WAL + 5s timeout + FULL sync")
        return True
    except Exception as e:
        logger.error(f"SQLite configuration failed: {e}")
        return False

# ============================================================
# PART 1 FIX 2: Atomic Balance Deduction (CRITICAL)
# ============================================================

def deduct_balance_atomic(user_id: int, amount: float, reason: str) -> Dict:
    """
    ATOMIC balance deduction with transaction isolation.

    Prevents race conditions:
    - User checks balance = 1000, needs 500
    - System lists 1000 >= 500 → PASS
    - User checks balance = 1000, needs 500
    - Both execute UPDATE → result should be 1000 - 500 - 500 = 0 (not 500!)

    Solution: Use BEGIN IMMEDIATE + single UPDATE statement

    Returns: {
        'ok': bool,
        'new_balance': float (if ok=True),
        'error': str (if ok=False),
        'code': str (error code for client)
    }
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")

        # BEGIN IMMEDIATE: exclusive lock, prevents race conditions
        conn.execute("BEGIN IMMEDIATE")

        try:
            # 1. Check user exists and get current balance
            cursor = conn.execute(
                "SELECT rub_balance FROM users WHERE user_id = ?",
                (user_id,)
            )
            row = cursor.fetchone()

            if not row:
                conn.execute("ROLLBACK")
                return {
                    'ok': False,
                    'error': 'User not found',
                    'code': 'USER_NOT_FOUND'
                }

            current_balance = row[0]

            # 2. Check if balance is sufficient
            if current_balance < amount:
                conn.execute("ROLLBACK")
                return {
                    'ok': False,
                    'error': f'Insufficient balance: need {amount}, have {current_balance}',
                    'code': 'INSUFFICIENT_BALANCE'
                }

            # 3. ATOMIC: Deduct balance in one UPDATE
            new_balance = current_balance - amount
            affected = conn.execute(
                "UPDATE users SET rub_balance = ? WHERE user_id = ?",
                (new_balance, user_id)
            ).rowcount

            if affected != 1:
                conn.execute("ROLLBACK")
                return {
                    'ok': False,
                    'error': 'Update failed (no rows affected)',
                    'code': 'UPDATE_ERROR'
                }

            # 4. Log transaction in same transaction
            log_id = f"log_{int(datetime.now().timestamp() * 1000)}"
            conn.execute(
                """INSERT INTO balance_logs
                   (log_id, user_id, operation, amount, before_balance, after_balance, reason, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (log_id, user_id, 'deduction', amount, current_balance, new_balance, reason, datetime.now().isoformat())
            )

            # 5. COMMIT all changes together
            conn.commit()

            logger.info(f"✓ Balance deducted: user={user_id}, amount={amount}, reason={reason}, new_balance={new_balance}")

            return {
                'ok': True,
                'new_balance': new_balance,
                'log_id': log_id
            }

        except Exception as e:
            conn.execute("ROLLBACK")
            raise

    except Exception as e:
        logger.error(f"Balance deduction error: {e}", exc_info=True)
        return {
            'ok': False,
            'error': str(e),
            'code': 'ERROR'
        }
    finally:
        try:
            conn.close()
        except:
            pass


# ============================================================
# PART 1 FIX 3: Safe Order Delivery with Atomicity
# ============================================================

def mark_order_delivering(order_id: str) -> bool:
    """
    Atomically transition order: pending → delivering

    Prevents double-delivery:
    - Request 1: Check status=pending, call Fragment, update to delivered
    - Request 2 (parallel): Check status=pending, call Fragment again (BUG!)

    Solution: Mark as 'delivering' BEFORE Fragment call, check that only 1 row updated

    Returns: True if successfully marked, False if already being delivered/completed
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("BEGIN IMMEDIATE")

        try:
            # Only mark as delivering if currently pending or failed
            affected = conn.execute(
                """UPDATE orders
                   SET delivery_status = 'delivering', updated_at = ?
                   WHERE order_id = ? AND delivery_status IN ('pending', 'failed')""",
                (datetime.now().isoformat(), order_id)
            ).rowcount

            conn.commit()

            if affected == 1:
                logger.info(f"✓ Order marked as delivering: {order_id}")
                return True
            else:
                logger.warning(f"Could not mark order as delivering (already in progress or completed): {order_id}")
                return False

        except Exception as e:
            conn.execute("ROLLBACK")
            raise

    except Exception as e:
        logger.error(f"Error marking order as delivering: {e}")
        return False
    finally:
        try:
            conn.close()
        except:
            pass


def mark_order_delivered(order_id: str, delivery_proof: str = None) -> bool:
    """
    Atomically mark order as delivered with proof.

    Args:
        order_id: Order ID
        delivery_proof: Fragment tx_hash or proof of delivery (optional)

    Returns: True if successfully marked, False otherwise
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("BEGIN IMMEDIATE")

        try:
            affected = conn.execute(
                """UPDATE orders
                   SET delivery_status = 'delivered', delivered_at = ?, delivery_proof = ?
                   WHERE order_id = ?""",
                (datetime.now().isoformat(), delivery_proof, order_id)
            ).rowcount

            conn.commit()

            if affected == 1:
                logger.info(f"✓ Order marked as delivered: {order_id}, proof={delivery_proof}")
                return True
            else:
                logger.warning(f"Could not mark order as delivered: {order_id}")
                return False

        except Exception as e:
            conn.execute("ROLLBACK")
            raise

    except Exception as e:
        logger.error(f"Error marking order as delivered: {e}")
        return False
    finally:
        try:
            conn.close()
        except:
            pass


def mark_order_failed(order_id: str, error_message: str = None) -> bool:
    """
    Atomically mark order delivery as failed with error details.

    Args:
        order_id: Order ID
        error_message: Error message (truncated to 500 chars)

    Returns: True if successfully marked, False otherwise
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("BEGIN IMMEDIATE")

        try:
            error_msg = (error_message or "Unknown error")[:500]
            affected = conn.execute(
                """UPDATE orders
                   SET delivery_status = 'failed',
                       delivery_attempts = delivery_attempts + 1,
                       last_delivery_error = ?,
                       updated_at = ?
                   WHERE order_id = ?""",
                (error_msg, datetime.now().isoformat(), order_id)
            ).rowcount

            conn.commit()

            if affected == 1:
                logger.error(f"✗ Order delivery failed: {order_id}, error={error_msg}")
                return True
            else:
                logger.warning(f"Could not mark order as failed: {order_id}")
                return False

        except Exception as e:
            conn.execute("ROLLBACK")
            raise

    except Exception as e:
        logger.error(f"Error marking order as failed: {e}")
        return False
    finally:
        try:
            conn.close()
        except:
            pass


def get_order_delivery_status(order_id: str) -> Optional[Dict]:
    """
    Get current delivery status of an order.

    Returns: {
        'status': str,
        'delivery_status': str,
        'delivery_proof': str (or None),
        'delivered_at': str (or None),
        'delivery_attempts': int,
        'last_delivery_error': str (or None)
    }
    or None if order not found
    """
    try:
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        cursor = conn.execute(
            """SELECT status, delivery_status, delivery_proof, delivered_at, delivery_attempts, last_delivery_error
               FROM orders WHERE order_id = ?""",
            (order_id,)
        )
        row = cursor.fetchone()
        conn.close()

        if row:
            return {
                'status': row[0],
                'delivery_status': row[1],
                'delivery_proof': row[2],
                'delivered_at': row[3],
                'delivery_attempts': row[4],
                'last_delivery_error': row[5]
            }
        return None

    except Exception as e:
        logger.error(f"Error getting order status: {e}")
        return None


# ============================================================
# INTEGRATION INSTRUCTIONS FOR api_server.py
# ============================================================
"""
1. ADD AT TOP OF FILE (after imports):
   from part1_helpers import (
       configure_sqlite,
       deduct_balance_atomic,
       mark_order_delivering,
       mark_order_delivered,
       mark_order_failed,
       get_order_delivery_status
   )

2. IN MAIN BLOCK (before app.run()):
   if __name__ == '__main__':
       configure_sqlite()  # Configure SQLite once at startup
       app.run(port=API_PORT, debug=False)

3. REPLACE BALANCE DEDUCTION IN /api/pay_balance ENDPOINT:
   OLD:
       balance = get_user_balance(user_id)
       if balance < amount:
           return error
       update_balance(user_id, balance - amount)

   NEW:
       result = deduct_balance_atomic(user_id, amount, reason="purchase_order_XYZ")
       if not result['ok']:
           return {'ok': False, 'error': result['error']}, 400
       new_balance = result['new_balance']

4. IN ORDER DELIVERY HANDLERS:
   # Mark as delivering BEFORE calling Fragment
   if not mark_order_delivering(order_id):
       return {'ok': False, 'error': 'Order already being delivered'}

   # Call Fragment API
   result = await buy_stars_via_fragment(...)

   # Update result
   if result['ok']:
       mark_order_delivered(order_id, result.get('tx_hash'))
   else:
       mark_order_failed(order_id, result.get('error'))
"""
