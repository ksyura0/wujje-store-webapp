-- PART 3: Backend migration for Wujje Store - Recipients & Order Details
-- This migration adds support for frequent recipients and enhanced order details

-- Table: frequent_recipients (store user's frequent recipients with metadata)
CREATE TABLE IF NOT EXISTS frequent_recipients (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  username TEXT NOT NULL,
  recipient_type TEXT DEFAULT 'telegram', -- 'telegram', 'steam', 'other'
  display_name TEXT,
  avatar TEXT,
  use_count INTEGER DEFAULT 1,
  last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id, username, recipient_type)
);

CREATE INDEX IF NOT EXISTS idx_frequent_recipients_user ON frequent_recipients(user_id, last_used_at DESC);

-- Add delivery details columns to orders table (if not exists)
-- SQLite doesn't support ALTER TABLE IF COLUMN NOT EXISTS, so we use this pattern:

-- Check if columns exist first (manual check recommended before running)
-- ALTER TABLE orders ADD COLUMN delivery_proof TEXT;
-- ALTER TABLE orders ADD COLUMN delivered_at TIMESTAMP;
-- ALTER TABLE orders ADD COLUMN delivery_status TEXT DEFAULT 'pending'; -- 'pending', 'processing', 'delivered', 'failed'

-- Note: If orders table already has these columns, skip the ALTER TABLE commands above.

-- For new installations, recommended orders table structure:
/*
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  item_id TEXT NOT NULL,
  item_label TEXT NOT NULL,
  target TEXT NOT NULL,
  quantity INTEGER DEFAULT 1,
  price_rub REAL,
  price_ton REAL,
  payment_method TEXT, -- 'rub_balance', 'ton_connect', 'stars'
  status TEXT DEFAULT 'pending', -- 'pending', 'paid', 'cancelled', 'refunded'
  delivery_status TEXT DEFAULT 'pending', -- 'pending', 'processing', 'delivered', 'failed'
  delivery_proof TEXT, -- Code, link, or proof of delivery
  delivered_at TIMESTAMP,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  paid_at TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
*/

-- Migration complete!
