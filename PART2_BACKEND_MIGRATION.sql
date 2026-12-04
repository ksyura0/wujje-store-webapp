-- ============================================================
-- PART 2: DATABASE MIGRATION FOR TON RATES & SYNC DATA
-- ============================================================

PRAGMA foreign_keys = OFF;

BEGIN TRANSACTION;

-- Create ton_rates table for rate history
CREATE TABLE IF NOT EXISTS ton_rates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rate_rub REAL NOT NULL,
    rate_with_spread REAL NOT NULL,
    source TEXT DEFAULT 'fetcher',
    fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ton_rates_fetched_at ON ton_rates(fetched_at DESC);

-- Add ton_rate_config table
CREATE TABLE IF NOT EXISTS ton_rate_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    spread_percent REAL DEFAULT 2.5,
    last_rate REAL,
    last_update DATETIME,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Initialize config if not exists
INSERT OR IGNORE INTO ton_rate_config (id, spread_percent, last_rate) VALUES (1, 2.5, 84);

-- Add sync_state table for tracking user data sync status
CREATE TABLE IF NOT EXISTS user_sync_state (
    user_id INTEGER PRIMARY KEY,
    last_sync DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_balance_sync DATETIME,
    last_orders_sync DATETIME,
    last_referral_sync DATETIME,
    FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- Add columns to users if not exist (for user-scoped caching keys)
CREATE TABLE IF NOT EXISTS users_new AS SELECT * FROM users;
ALTER TABLE users_new ADD COLUMN session_key TEXT UNIQUE;
DROP TABLE users;
ALTER TABLE users_new RENAME TO users;

-- Ensure promo_redemptions table exists
CREATE TABLE IF NOT EXISTS promo_redemptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    promo_code TEXT NOT NULL,
    discount_percent REAL,
    redeemed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    UNIQUE(user_id, promo_code)
);

CREATE INDEX IF NOT EXISTS idx_promo_redemptions_user ON promo_redemptions(user_id);

COMMIT;

PRAGMA foreign_keys = ON;
