# ============================================================
# PART 2: LIVE TON RATE FETCHER & PRICE CALCULATOR
# ============================================================
# Копируй в /opt/bot/ на VPS как ton_rate_fetcher.py
# ============================================================

import asyncio
import aiohttp
import sqlite3
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

DB_PATH = "/opt/bot/wujje.db"
CACHE_TTL_SEC = 60  # Cache TON rate for 60 seconds max
FETCH_INTERVAL_SEC = 30  # Update rate every 30 seconds
SAFE_SPREAD_PERCENT = 2.5  # Markup for safety (2.5% above market)

# Public rate sources (fallback order)
RATE_SOURCES = [
    {
        "name": "CoinGecko",
        "url": "https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub&include_market_cap=false",
        "parse": lambda data: data.get("the-open-network", {}).get("rub")
    },
    {
        "name": "CoinGecko-USD",
        "url": "https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd",
        "parse": lambda data: None  # Will handle USD->RUB conversion
    },
    {
        "name": "OKX",
        "url": "https://www.okx.com/api/v5/market/ticker?instId=TON-USDT",
        "parse": lambda data: None  # Will handle USDT->RUB
    }
]

class TONRateFetcher:
    """
    Background service for live TON/RUB rate fetching and caching.

    Features:
    - Fetches from multiple sources with fallbacks
    - Caches in memory + SQLite
    - Automatic updates every 30 seconds
    - Applies safety markup (spread)
    - Thread-safe rate storage
    """

    def __init__(self, db_path: str = DB_PATH, spread_percent: float = SAFE_SPREAD_PERCENT):
        self.db_path = db_path
        self.spread_percent = spread_percent
        self.current_rate = None
        self.last_update = None
        self.last_valid_rate = None
        self.session = None
        self.running = False

    async def init(self):
        """Initialize async HTTP session"""
        self.session = aiohttp.ClientSession()
        await self._ensure_table()
        await self._load_last_valid_rate()
        logger.info(f"TONRateFetcher initialized. Last valid rate: {self.last_valid_rate} RUB")

    async def close(self):
        """Close HTTP session"""
        if self.session:
            await self.session.close()

    async def _ensure_table(self):
        """Ensure ton_rates table exists in SQLite"""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ton_rates (
                    id INTEGER PRIMARY KEY,
                    rate_rub REAL NOT NULL,
                    rate_with_spread REAL NOT NULL,
                    source TEXT,
                    fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Keep only last 1000 records
            conn.execute("DELETE FROM ton_rates WHERE id NOT IN (SELECT id FROM ton_rates ORDER BY id DESC LIMIT 1000)")
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to ensure ton_rates table: {e}")

    async def _load_last_valid_rate(self):
        """Load last valid rate from database on startup"""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            cursor = conn.execute(
                "SELECT rate_rub, fetched_at FROM ton_rates ORDER BY id DESC LIMIT 1"
            )
            row = cursor.fetchone()
            conn.close()

            if row:
                self.last_valid_rate = row[0]
                logger.info(f"Loaded last valid TON rate from DB: {self.last_valid_rate} RUB")
        except Exception as e:
            logger.warning(f"Could not load last TON rate from DB: {e}")

    async def _fetch_from_coingecko(self) -> Optional[float]:
        """Fetch TON/RUB rate directly from CoinGecko"""
        try:
            url = "https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub"
            async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    rate = data.get("the-open-network", {}).get("rub")
                    if rate and rate > 0:
                        logger.info(f"✓ TON rate from CoinGecko: {rate} RUB")
                        return rate
        except Exception as e:
            logger.warning(f"CoinGecko fetch failed: {e}")
        return None

    async def _fetch_from_okx(self) -> Optional[float]:
        """Fetch TON/USDT from OKX and convert to RUB"""
        try:
            # Get TON/USDT
            url_ton = "https://www.okx.com/api/v5/market/ticker?instId=TON-USDT"
            async with self.session.get(url_ton, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    ton_usdt = float(data.get("data", [{}])[0].get("last", 0))

                    if ton_usdt > 0:
                        # Get USDT/RUB (approximate from USD/RUB via CoinGecko)
                        url_usd = "https://api.coingecko.com/api/v3/simple/price?ids=usd&vs_currencies=rub"
                        async with self.session.get(url_usd, timeout=aiohttp.ClientTimeout(total=5)) as resp2:
                            if resp2.status == 200:
                                usd_data = await resp2.json()
                                usdt_rub = usd_data.get("usd", {}).get("rub", 100)  # Fallback to ~100 RUB/USD
                                ton_rub = ton_usdt * usdt_rub
                                logger.info(f"✓ TON rate from OKX: {ton_usdt} USDT = {ton_rub} RUB")
                                return ton_rub
        except Exception as e:
            logger.warning(f"OKX fetch failed: {e}")
        return None

    async def _fetch_from_bybit(self) -> Optional[float]:
        """Fetch TON/USDT from Bybit and convert to RUB"""
        try:
            url = "https://api.bybit.com/v5/market/tickers?category=linear&symbol=TONUSDT"
            async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    ton_usdt = float(data.get("result", {}).get("list", [{}])[0].get("lastPrice", 0))

                    if ton_usdt > 0:
                        # Approximate USDT/RUB
                        url_usd = "https://api.coingecko.com/api/v3/simple/price?ids=usd&vs_currencies=rub"
                        async with self.session.get(url_usd, timeout=aiohttp.ClientTimeout(total=5)) as resp2:
                            if resp2.status == 200:
                                usd_data = await resp2.json()
                                usdt_rub = usd_data.get("usd", {}).get("rub", 100)
                                ton_rub = ton_usdt * usdt_rub
                                logger.info(f"✓ TON rate from Bybit: {ton_usdt} USDT = {ton_rub} RUB")
                                return ton_rub
        except Exception as e:
            logger.warning(f"Bybit fetch failed: {e}")
        return None

    async def fetch_rate(self) -> Optional[float]:
        """
        Fetch TON rate from available sources.
        Returns rate with safety spread applied.
        """
        if not self.session:
            logger.error("Session not initialized")
            return None

        # Try sources in order
        rate = None
        for fetcher in [self._fetch_from_coingecko, self._fetch_from_okx, self._fetch_from_bybit]:
            rate = await fetcher()
            if rate:
                break

        if not rate:
            logger.warning(f"All TON rate sources failed. Using last valid: {self.last_valid_rate}")
            rate = self.last_valid_rate

        if not rate:
            logger.error("No valid TON rate available")
            return None

        # Store in memory
        self.current_rate = rate
        self.last_update = datetime.now()
        self.last_valid_rate = rate

        # Apply spread and save to DB
        rate_with_spread = rate * (1 + self.spread_percent / 100)

        try:
            conn = sqlite3.connect(self.db_path, timeout=5.0)
            conn.execute(
                "INSERT INTO ton_rates (rate_rub, rate_with_spread, source, fetched_at) VALUES (?, ?, ?, ?)",
                (rate, rate_with_spread, "fetcher", datetime.now().isoformat())
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Failed to save rate to DB: {e}")

        logger.info(f"✓ TON rate updated: {rate} RUB (with spread: {rate_with_spread})")
        return rate_with_spread

    async def start_background_fetch(self):
        """Start background fetching loop"""
        self.running = True
        logger.info(f"Starting TON rate fetcher (interval: {FETCH_INTERVAL_SEC}s)")

        while self.running:
            try:
                await self.fetch_rate()
            except Exception as e:
                logger.error(f"Background fetch error: {e}")

            await asyncio.sleep(FETCH_INTERVAL_SEC)

    def stop_background_fetch(self):
        """Stop background fetching"""
        self.running = False
        logger.info("TON rate fetcher stopped")

    def get_current_rate(self) -> Optional[float]:
        """Get current cached rate (with spread)"""
        if self.current_rate and self.last_update:
            # Check if cache is fresh (within TTL)
            age = (datetime.now() - self.last_update).total_seconds()
            if age < CACHE_TTL_SEC:
                return self.current_rate

        logger.warning(f"TON rate cache stale (age: {age}s), will refetch")
        return None

    def get_rate_info(self) -> Dict:
        """Get rate and metadata"""
        return {
            "rate": self.current_rate,
            "last_valid_rate": self.last_valid_rate,
            "last_update": self.last_update.isoformat() if self.last_update else None,
            "spread_percent": self.spread_percent,
            "cache_age_sec": (datetime.now() - self.last_update).total_seconds() if self.last_update else None
        }

    @staticmethod
    def rub_to_ton(amount_rub: float, rate: float) -> float:
        """Convert RUB to TON using given rate"""
        if rate <= 0:
            return 0
        return amount_rub / rate

    @staticmethod
    def ton_to_rub(amount_ton: float, rate: float) -> float:
        """Convert TON to RUB using given rate"""
        return amount_ton * rate


# Global instance
_fetcher_instance = None


def get_ton_fetcher() -> TONRateFetcher:
    """Get or create global fetcher instance"""
    global _fetcher_instance
    if not _fetcher_instance:
        _fetcher_instance = TONRateFetcher()
    return _fetcher_instance


async def init_ton_fetcher():
    """Initialize fetcher at app startup"""
    fetcher = get_ton_fetcher()
    await fetcher.init()
    # Start background task
    asyncio.create_task(fetcher.start_background_fetch())
    return fetcher


def stop_ton_fetcher():
    """Stop fetcher at app shutdown"""
    fetcher = get_ton_fetcher()
    fetcher.stop_background_fetch()
    asyncio.create_task(fetcher.close())
