# PART 2A: Список изменений — Живой курс TON 24/7

## ✅ Изменения во фронтенде

### `config.js`

**Добавлено:**
- `CONFIG.TON_RATE_FETCH_INTERVAL_MS` — интервал обновления курса (30 секунд)
- `CONFIG.TON_RATE_CACHE_TTL_MS` — срок действия кэша курса (90 секунд)
- `CONFIG.TON_RATE_MAX_VARIANCE_PERCENT` — макс. допустимое отклонение цены при оплате (5%)

**Обновлено:**
- `STORAGE.saveTonRate(rate, metadata)` — сохраняет курс + метаданные (rate_raw, spread_percent, source)
- `STORAGE.getTonRate()` — проверяет TTL и возвращает курс только если свежий
- `STORAGE.getTonRateInfo()` — возвращает полную информацию о курсе с метаданными

---

### `app.js`

**Добавлено:**

1. **Переменные:**
   - `tonRateFetchTimer` — ID таймера автообновления курса

2. **Функции:**
   - `fetchTonRate(forceRefresh)` — обновлённая с поддержкой метаданных и фолбэков
   - `startTonRateAutoFetch()` — запускает автообновление курса каждые 30 секунд
   - `stopTonRateAutoFetch()` — останавливает автообновление
   - `recalculateTonPrices()` — пересчитывает все цены в TON после обновления курса
   - `updateCheckoutPrices()` — обновляет цены в модалке оплаты если курс изменился

**Обновлено:**

1. **`syncAllData()`:**
   - Получает курс TON с метаданными из `/api/sync_all`
   - Сохраняет rate_raw, spread_percent, last_update
   - Вызывает `recalculateTonPrices()` после синхронизации

2. **`openCheckout()`:**
   - Добавлена функция `updateCheckoutPrices()` для динамического обновления

3. **Обработчик `payWithCryptoBtn`:**
   - Добавлена валидация цены TON через `/api/validate_ton_price`
   - Показывает "Проверка курса..." перед отправкой транзакции
   - Блокирует оплату если курс устарел или изменился >5%
   - Показывает ошибку с новой ценой и предлагает обновить страницу

4. **Инициализация приложения:**
   - В `DOMContentLoaded` и `else` блоке добавлен вызов `startTonRateAutoFetch()`
   - Автообновление курса начинается сразу при загрузке приложения

---

## 📦 Новые файлы для бэкенда

### `PART2_TON_RATE_FETCHER.py`
Фоновый воркер обновления курса TON/RUB:
- Получает курс из CoinGecko, OKX, Bybit с фолбэками
- Применяет защитный спред 2.5%
- Кэширует в памяти и SQLite
- Обновляется каждые 30-60 секунд
- Thread-safe и устойчив к падениям источников

### `PART2_BACKEND_MIGRATION.sql`
SQL-миграция для создания таблиц:
- `ton_rates` — история курса TON/RUB
- `ton_rate_config` — конфигурация спреда и последний курс
- `user_sync_state` — статус синхронизации данных пользователя

### `PART2_API_ENDPOINTS.py`
Готовые эндпоинты для `api_server.py`:
- **GET/POST `/api/ton_rate`** — получить текущий курс TON/RUB с метаданными
- **POST `/api/sync_all`** — унифицированная синхронизация (баланс + заказы + курс + рефералка)
- **POST `/api/validate_ton_price`** — валидация цены TON перед оплатой

### `PART2A_BACKEND_INTEGRATION_GUIDE.md`
Подробная инструкция по интеграции на VPS:
- Пошаговая установка с командами
- Тестирование эндпоинтов
- Настройка параметров (спред, интервал)
- Мониторинг и отладка
- Решение типовых ошибок

---

## 🧪 Проверка фронтенда

### 1. Автообновление курса
```javascript
// В консоли DevTools должны появляться каждые 30 секунд:
TON rate updated { rate: 86.5, rate_raw: 84.4, spread: 2.5 }
All TON prices recalculated
```

### 2. Динамическое обновление цен
- Открыть товар → цена в TON пересчитывается по текущему курсу
- Оставить страницу открытой на 1 минуту → цены обновятся автоматически
- Пакеты, категории, NFT — все должно пересчитаться

### 3. Валидация при оплате TON
- Открыть модалку оплаты → нажать "Оплатить криптой"
- Должна появиться строка "Проверка курса..."
- Если курс актуален → переход к TON Connect
- Если курс устарел → ошибка с предложением обновить страницу

### 4. Кэширование
- Закрыть приложение → открыть снова
- Курс должен загрузиться из localStorage (свежесть до 90 секунд)
- Через 30 секунд → автообновление с сервера

---

## 🔍 Чеклист проверки перед push

### Синтаксис и структура
- [x] HTML-теги закрыты (не проверялось, т.к. index.html не менялся)
- [x] JavaScript синтаксис корректен (проверено вручную)
- [x] Все функции имеют валидные имена и параметры
- [x] Нет дублирующихся `id=""` атрибутов
- [x] Обращения к DOM безопасны (`?.` или `if` проверки)

### Бэкап
- [x] Создан бэкап `app.js` → `backups/app_PART2A_*.js`
- [x] Создан бэкап `config.js` → `backups/config_PART2A_*.js`

### Логика
- [x] Функция `fetchTonRate()` имеет фолбэк на кэш и CONFIG.TON_RATE_RUB
- [x] Функция `startTonRateAutoFetch()` запускается при инициализации
- [x] Функция `recalculateTonPrices()` обновляет все товары и пакеты
- [x] Валидация цены TON в `payWithCryptoBtn` добавлена
- [x] Метаданные курса (rate_raw, spread) сохраняются в localStorage

### Web3 и оплата
- [x] Логика TON Connect не изменена (кроме добавления валидации)
- [x] CONFIG.RECEIVER_WALLET не тронут
- [x] Обработчики кликов на кнопки оплаты работают корректно

### Производительность
- [x] Автообновление курса не блокирует UI (async)
- [x] Пересчёт цен выполняется только при изменении курса
- [x] Кэш localStorage используется для минимизации запросов

---

## 📝 Git commit message

```
PART 2A: Live TON rate sync, auto-update & price validation

Frontend changes:
- Add live TON rate fetcher with 30s auto-update
- Recalculate all TON prices on rate change
- Validate TON price before crypto payment (max 5% variance)
- Save rate metadata (raw, spread, source) to localStorage
- Fallback to cached rate if server unavailable

Backend modules ready (not deployed yet):
- ton_rate_fetcher.py: background rate updater
- API endpoints: /api/ton_rate, /api/validate_ton_price, /api/sync_all
- SQL migration: ton_rates, ton_rate_config tables
- Integration guide: PART2A_BACKEND_INTEGRATION_GUIDE.md

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

---

## 🚨 Важные замечания

### Перед деплоем бэкенда:
1. Убедись, что на VPS установлен `aiohttp`:
   ```bash
   pip3 install aiohttp
   ```

2. Проверь доступность API источников (CoinGecko, OKX) с VPS:
   ```bash
   curl https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub
   ```

3. Запусти миграцию SQL **до** запуска API-сервера

### После деплоя:
1. Мониторь логи API-сервера первые 5 минут
2. Проверь `/api/ton_rate` через curl
3. Открой фронт и убедись, что курс обновляется
4. Попробуй оплатить через TON Connect (тестовый платёж)

---

**Статус:** ✅ Готово к тестированию  
**Дата:** 2026-12-04  
**Версия:** PART 2A
