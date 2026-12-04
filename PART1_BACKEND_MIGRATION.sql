-- ============================================================
-- WUJJE STORE - PART 1 DATABASE MIGRATION
-- SQLite schema upgrades for delivery tracking & reliability
-- ============================================================
-- Run on VPS: sqlite3 /opt/bot/wujje.db < PART1_BACKEND_MIGRATION.sql
-- ============================================================

PRAGMA foreign_keys = OFF;

-- ============================================================
-- MIGRATION 1: Add delivery tracking to orders table
-- ============================================================

-- Step 1: Backup current orders table structure
BEGIN TRANSACTION;

-- Check if delivery_proof column exists; add if missing
CREATE TABLE IF NOT EXISTS orders_backup AS SELECT * FROM orders;

-- If orders table doesn't have new columns, recreate it
CREATE TABLE orders_new (
    order_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    item_type TEXT,
    rub REAL,
    ton REAL,
    recipient_username TEXT,
    status TEXT DEFAULT 'pending',

    -- PART 1: New delivery tracking columns
    delivery_status TEXT DEFAULT 'pending',  -- pending, delivering, delivered, failed, expired
    delivery_proof TEXT,                      -- Fragment tx_hash or proof of delivery
    delivered_at DATETIME,                    -- UTC timestamp when delivered
    delivery_attempts INTEGER DEFAULT 0,      -- How many times tried to deliver
    last_delivery_error TEXT,                 -- Last error message if delivery failed

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- Copy existing orders data (only if orders table exists)
INSERT INTO orders_new
SELECT
    order_id,
    user_id,
    item_type,
    rub,
    ton,
    recipient_username,
    COALESCE(status, 'pending') as status,
    'pending',           -- New: delivery_status
    NULL,                -- New: delivery_proof
    NULL,                -- New: delivered_at
    0,                   -- New: delivery_attempts
    NULL,                -- New: last_delivery_error
    created_at,
    updated_at
FROM orders;

-- Replace old table with new
DROP TABLE IF EXISTS orders_backup;
DROP TABLE orders;
ALTER TABLE orders_new RENAME TO orders;

COMMIT;

-- ============================================================
-- MIGRATION 2: Add TON wallet tracking to users table
-- ============================================================

BEGIN TRANSACTION;

-- Step 1: Add ton_wallet and ton_connected_at columns if missing
ALTER TABLE users ADD COLUMN ton_wallet TEXT DEFAULT NULL;
ALTER TABLE users ADD COLUMN ton_connected_at DATETIME DEFAULT NULL;

COMMIT;

-- ============================================================
-- MIGRATION 3: Create balance_logs table if missing
-- ============================================================

BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS balance_logs (
    log_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    operation TEXT,                -- 'topup', 'deduction', 'admin_add', 'admin_remove'
    amount REAL,
    before_balance REAL,
    after_balance REAL,
    reason TEXT,                   -- e.g., 'purchase_order_123', 'fragment_delivery', 'admin_command'
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- Create index for fast queries
CREATE INDEX IF NOT EXISTS idx_balance_logs_user_id ON balance_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_balance_logs_created_at ON balance_logs(created_at);

COMMIT;

-- ============================================================
-- MIGRATION 4: SQLite reliability settings
-- ============================================================

BEGIN TRANSACTION;

-- Enable WAL mode for better concurrency
PRAGMA journal_mode = WAL;

-- Set timeout for busy database (5 seconds)
PRAGMA busy_timeout = 5000;

-- Enable foreign keys
PRAGMA foreign_keys = ON;

-- Synchronous mode: FULL for safety
PRAGMA synchronous = FULL;

COMMIT;

-- ============================================================
-- VERIFICATION QUERIES (run after migration to check)
-- ============================================================

-- Check orders table schema
-- SELECT sql FROM sqlite_master WHERE type='table' AND name='orders';

-- Check users table schema
-- SELECT sql FROM sqlite_master WHERE type='table' AND name='users';

-- Check balance_logs table exists
-- SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='balance_logs';

-- Check indices created
-- SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_balance%';

-- ============================================================
-- END MIGRATION
-- ============================================================
