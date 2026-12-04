/**
 * Wujje Store Configuration & Utilities
 * Contains constants, validators, and helper functions
 */

const CONFIG = {
  // Rate and Markup (deprecated - now fetched live from server)
  TON_RATE_RUB: 84,  // Fallback only
  SAFE_MARKUP: 1.12,

  // API Configuration
  API_BASE: "https://outcomes-poster-vista-prophet.trycloudflare.com",
  DEFAULT_PAY_URL: "https://t.tb.ru/pm_short/2L0Yb9q9Ehb",

  // Blockchain
  RECEIVER_WALLET: "UQACI8bEF66IOMZr7mNEsxR3dQi-eEp29G2fH18Wrr03gmxp",
  MANIFEST_URL: "https://ksyura0.github.io/wujje-store-webapp/tonconnect-manifest.json",

  // PART 2A: TON Rate Settings
  TON_RATE_FETCH_INTERVAL_MS: 30000,  // Fetch every 30s
  TON_RATE_CACHE_TTL_MS: 90000,       // Cache valid for 90s
  TON_RATE_MAX_VARIANCE_PERCENT: 5,   // Max allowed price variance at checkout

  // PART 2B: Sync Settings
  SYNC_DEBOUNCE_MS: 2000,            // Minimum time between syncs
  SYNC_CACHE_TTL_MS: 30000,          // Consider data fresh for 30s

  // Storage Keys (localStorage) - PART 2B: fully user-scoped
  ORDERS_KEY: (userId) => `wujje_orders_${userId}_v3`,
  RECENT_KEY: (userId) => `wujje_recent_${userId}_v3`,
  PROMO_KEY: (userId) => `wujje_promo_${userId}_v3`,
  THEME_KEY: "wujje_theme_v1",
  BALANCE_KEY: (userId) => `wujje_balance_${userId}_v3`,
  TON_RATE_KEY: "wujje_ton_rate_live",
  LAST_SYNC_KEY: (userId) => `wujje_sync_${userId}_v3`,
  REFERRAL_KEY: (userId) => `wujje_referral_${userId}_v3`,
  STATS_KEY: (userId) => `wujje_stats_${userId}_v3`
};

/**
 * Input Validators
 */
const VALIDATORS = {
  /**
   * Validate username format
   * @param {string} username - Username to validate
   * @returns {boolean}
   */
  isValidUsername(username) {
    if (!username || typeof username !== "string") return false;
    const clean = username.trim();
    const norm = clean.startsWith("@") ? clean : `@${clean}`;
    return norm.length >= 5 && /^@[a-zA-Z0-9_]{4,32}$/.test(norm);
  },

  /**
   * Validate stars amount
   * @param {number} stars - Stars count
   * @returns {boolean}
   */
  isValidStarsAmount(stars) {
    const n = Number(stars);
    return Number.isInteger(n) && n >= 1 && n <= 100000;
  },

  /**
   * Validate RUB amount
   * @param {number} rub - Rubles amount
   * @returns {boolean}
   */
  isValidRubAmount(rub) {
    const n = Number(rub);
    return !isNaN(n) && n >= 10 && n <= 999999;
  },

  /**
   * Validate promo code format
   * @param {string} code - Promo code
   * @returns {boolean}
   */
  isValidPromoCode(code) {
    if (!code || typeof code !== "string") return false;
    return /^[A-Z0-9]{3,20}$/.test(code.trim().toUpperCase());
  }
};

/**
 * API Helper - PART 2: Added live TON rate sync & unified data sync
 */
const API = {
  /**
   * Safe fetch with error handling
   * @param {string} endpoint - API endpoint
   * @param {object} payload - Request payload
   * @returns {Promise<object|null>}
   */
  async call(endpoint, payload = {}) {
    try {
      const response = await fetch(`${CONFIG.API_BASE}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!response.ok) {
        return null;
      }

      const data = await response.json();
      return data;
    } catch (error) {
      return null;
    }
  },

  /**
   * Resolve Telegram username
   */
  async resolveUsername(username) {
    if (!VALIDATORS.isValidUsername(username)) return null;
    const clean = username.startsWith("@") ? username : `@${username}`;
    return await this.call("/api/resolve_username", { username: clean });
  },

  /**
   * Sync user balance
   */
  async syncBalance(initData) {
    if (!initData) return null;
    return await this.call("/api/balance", { initData });
  },

  /**
   * PART 2: Get live TON rate
   */
  async getTonRate() {
    try {
      const response = await fetch(`${CONFIG.API_BASE}/api/ton_rate`);
      if (response.ok) {
        const data = await response.json();
        return data;
      }
      return null;
    } catch (error) {
      return null;
    }
  },

  /**
   * PART 2: Unified sync - balance, orders, referral, TON rate
   */
  async syncAll(initData) {
    if (!initData) return null;
    return await this.call("/api/sync_all", { initData });
  },

  /**
   * PART 2: Validate TON price at checkout
   */
  async validateTonPrice(initData, amountRub, clientQuotedTon) {
    if (!initData) return null;
    return await this.call("/api/validate_ton_price", {
      initData,
      amount_rub: amountRub,
      client_quoted_ton: clientQuotedTon,
      max_variance_percent: 5
    });
  },

  /**
   * Process payment
   */
  async payWithBalance(initData, stars, target) {
    if (!VALIDATORS.isValidUsername(target)) return null;
    return await this.call("/api/pay_balance", { initData, stars, target });
  },

  /**
   * Get referral info
   */
  async getReferralInfo(initData) {
    if (!initData) return null;
    return await this.call("/api/referral", { initData });
  },

  /**
   * Claim referral earnings
   */
  async claimReferral(initData) {
    if (!initData) return null;
    return await this.call("/api/referral/claim", { initData });
  },

  /**
   * Apply promo code
   */
  async applyPromoCode(initData, code) {
    if (!VALIDATORS.isValidPromoCode(code)) return null;
    return await this.call("/api/promo", { initData, code: code.toUpperCase() });
  },

  /**
   * Request topup
   */
  async requestTopup(initData, amountRub, method = "СБП / QR", promoCode = null) {
    if (!VALIDATORS.isValidRubAmount(amountRub)) return null;
    return await this.call("/api/topup", {
      initData,
      amount_rub: amountRub,
      method,
      promo_code: promoCode
    });
  },

  /**
   * Get gifts list with Telegram auth
   */
  async getGifts() {
    try {
      const tg = window.Telegram?.WebApp;
      const initData = tg?.initData || "";

      let url = `${CONFIG.API_BASE}/api/gifts`;
      if (initData) {
        url += `?initData=${encodeURIComponent(initData)}`;
      }

      const headers = { method: "GET" };
      if (initData) {
        headers["X-Telegram-Init-Data"] = initData;
      }

      const response = await fetch(url, headers);
      if (!response.ok) {
        return null;
      }
      return await response.json();
    } catch (error) {
      return null;
    }
  },

  /**
   * Pay with balance for gift
   */
  async payGiftWithBalance(initData, target, giftId) {
    return await this.call("/api/pay_balance", {
      initData,
      target,
      gift_id: giftId
    });
  },

  /**
   * Pay with balance for stars
   */
  async payStarsWithBalance(initData, stars, target) {
    return await this.call("/api/pay_balance", {
      initData,
      stars,
      target
    });
  }
};

/**
 * Storage Helper - PART 2: User-scoped keys to prevent cross-account data leaks
 */
const STORAGE = {
  /**
   * Get user ID for scoped storage
   */
  getUserId() {
    try {
      const tg = window.Telegram?.WebApp;
      if (tg?.initData) {
        const params = new URLSearchParams(tg.initData);
        const userJson = params.get('user');
        if (userJson) {
          const user = JSON.parse(userJson);
          return user.id;
        }
      }
    } catch (e) {}
    return 'anonymous';
  },

  /**
   * Safe JSON parse from localStorage
   */
  getJSON(key, defaultValue = null) {
    try {
      const item = localStorage.getItem(key);
      return item ? JSON.parse(item) : defaultValue;
    } catch (error) {
      return defaultValue;
    }
  },

  /**
   * Safe JSON stringify to localStorage
   */
  setJSON(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (error) {
      return false;
    }
  },

  /**
   * Get orders list
   */
  getOrders() {
    const userId = this.getUserId();
    const key = typeof CONFIG.ORDERS_KEY === 'function' ? CONFIG.ORDERS_KEY(userId) : CONFIG.ORDERS_KEY;
    return this.getJSON(key, []);
  },

  /**
   * Save order
   */
  saveOrder(order) {
    const userId = this.getUserId();
    const key = typeof CONFIG.ORDERS_KEY === 'function' ? CONFIG.ORDERS_KEY(userId) : CONFIG.ORDERS_KEY;
    const list = this.getOrders();
    list.unshift(order);
    return this.setJSON(key, list.slice(0, 50));
  },

  /**
   * Clear orders
   */
  clearOrders() {
    try {
      const userId = this.getUserId();
      const key = typeof CONFIG.ORDERS_KEY === 'function' ? CONFIG.ORDERS_KEY(userId) : CONFIG.ORDERS_KEY;
      localStorage.removeItem(key);
      return true;
    } catch (error) {
      return false;
    }
  },

  /**
   * PART 3: Get recent recipients with metadata
   */
  getRecentRecipients() {
    const userId = this.getUserId();
    const key = typeof CONFIG.RECENT_KEY === 'function' ? CONFIG.RECENT_KEY(userId) : CONFIG.RECENT_KEY;
    return this.getJSON(key, []);
  },

  /**
   * PART 3: Save recipient with metadata
   * @param {object} recipient - { username, type: 'telegram'|'steam'|'roblox', displayName?, avatarUrl? }
   */
  saveRecentRecipient(recipient) {
    if (!recipient || !recipient.username) return false;
    const userId = this.getUserId();
    const key = typeof CONFIG.RECENT_KEY === 'function' ? CONFIG.RECENT_KEY(userId) : CONFIG.RECENT_KEY;

    const list = this.getRecentRecipients()
      .filter(r => r.username.toLowerCase() !== recipient.username.toLowerCase());

    list.unshift({
      username: recipient.username,
      type: recipient.type || 'telegram',
      displayName: recipient.displayName || recipient.username,
      avatarUrl: recipient.avatarUrl || null,
      timestamp: Date.now()
    });

    return this.setJSON(key, list.slice(0, 6)); // Store top 6 recipients
  },

  /**
   * PART 3: Legacy support - Get recent usernames (plain strings for backward compat)
   */
  getRecentUsers() {
    const recipients = this.getRecentRecipients();
    return recipients.map(r => r.username || r);
  },

  /**
   * PART 3: Legacy support - Save username (converts to new format)
   */
  saveRecentUser(username) {
    if (!VALIDATORS.isValidUsername(username)) return false;
    return this.saveRecentRecipient({ username, type: 'telegram' });
  },

  /**
   * PART 2A: Save TON rate with metadata
   */
  saveTonRate(rate, metadata = {}) {
    return this.setJSON(CONFIG.TON_RATE_KEY, {
      rate,
      rate_raw: metadata.rate_raw || rate,
      spread_percent: metadata.spread_percent || 0,
      timestamp: Date.now(),
      last_update: metadata.last_update || new Date().toISOString(),
      source: metadata.source || 'server'
    });
  },

  /**
   * PART 2A: Get cached TON rate (checks TTL)
   */
  getTonRate() {
    const cached = this.getJSON(CONFIG.TON_RATE_KEY, null);
    if (cached && cached.timestamp) {
      const age = Date.now() - cached.timestamp;
      if (age < CONFIG.TON_RATE_CACHE_TTL_MS) {
        return cached.rate;
      }
    }
    return null;
  },

  /**
   * PART 2B: Get full TON rate info (rate + metadata)
   */
  getTonRateInfo() {
    return this.getJSON(CONFIG.TON_RATE_KEY, null);
  },

  /**
   * PART 2B: Save referral stats
   */
  saveReferralStats(userId, stats) {
    const key = typeof CONFIG.REFERRAL_KEY === 'function' ? CONFIG.REFERRAL_KEY(userId) : `wujje_referral_${userId}_v3`;
    return this.setJSON(key, {
      ...stats,
      timestamp: Date.now()
    });
  },

  /**
   * PART 2B: Get cached referral stats
   */
  getReferralStats(userId) {
    const key = typeof CONFIG.REFERRAL_KEY === 'function' ? CONFIG.REFERRAL_KEY(userId) : `wujje_referral_${userId}_v3`;
    const cached = this.getJSON(key, null);
    if (cached && cached.timestamp && Date.now() - cached.timestamp < CONFIG.SYNC_CACHE_TTL_MS) {
      return cached;
    }
    return null;
  },

  /**
   * PART 2B: Save user stats (spent, stars, orders count)
   */
  saveUserStats(userId, stats) {
    const key = typeof CONFIG.STATS_KEY === 'function' ? CONFIG.STATS_KEY(userId) : `wujje_stats_${userId}_v3`;
    return this.setJSON(key, {
      ...stats,
      timestamp: Date.now()
    });
  },

  /**
   * PART 2B: Get cached user stats
   */
  getUserStats(userId) {
    const key = typeof CONFIG.STATS_KEY === 'function' ? CONFIG.STATS_KEY(userId) : `wujje_stats_${userId}_v3`;
    return this.getJSON(key, null);
  },

  /**
   * PART 2B: Mark last sync timestamp
   */
  markLastSync(userId) {
    const key = typeof CONFIG.LAST_SYNC_KEY === 'function' ? CONFIG.LAST_SYNC_KEY(userId) : `wujje_sync_${userId}_v3`;
    return this.setJSON(key, { timestamp: Date.now() });
  },

  /**
   * PART 2B: Check if sync is needed (based on debounce)
   */
  shouldSync(userId) {
    const key = typeof CONFIG.LAST_SYNC_KEY === 'function' ? CONFIG.LAST_SYNC_KEY(userId) : `wujje_sync_${userId}_v3`;
    const cached = this.getJSON(key, null);
    if (!cached || !cached.timestamp) return true;
    return Date.now() - cached.timestamp > CONFIG.SYNC_DEBOUNCE_MS;
  }
};

// Export for use in HTML
if (typeof window !== "undefined") {
  window.CONFIG = CONFIG;
  window.VALIDATORS = VALIDATORS;
  window.API = API;
  window.STORAGE = STORAGE;
}

