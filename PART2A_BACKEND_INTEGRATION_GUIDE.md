# PART 2A: Интеграция живого курса TON — Инструкция для бэкенда

## 📦 Готовые модули бэкенда

Все файлы подготовлены и находятся в корне репозитория:

1. **`PART2_TON_RATE_FETCHER.py`** — фоновый воркер обновления курса TON/RUB
2. **`PART2_BACKEND_MIGRATION.sql`** — SQL-миграция для создания таблиц
3. **`PART2_API_ENDPOINTS.py`** — готовые эндпоинты для API-сервера

---

## 🚀 Порядок интеграции на VPS

### Шаг 1: Подключиться к VPS и перейти в папку бэкенда

```bash
ssh your_user@your_vps_ip
cd /opt/bot
```

---

### Шаг 2: Применить SQL-миграцию к базе данных

```bash
sqlite3 wujje.db < PART2_BACKEND_MIGRATION.sql
```

**Проверка:**
```bash
sqlite3 wujje.db "SELECT * FROM ton_rate_config;"
```

Должна вернуться строка с `spread_percent = 2.5`.

---

### Шаг 3: Скопировать `ton_rate_fetcher.py` на VPS

**Вариант 1: Если файл уже в репозитории на VPS:**
```bash
cp PART2_TON_RATE_FETCHER.py ton_rate_fetcher.py
```

**Вариант 2: Если нужно скопировать вручную:**
```bash
# На локальной машине
scp PART2_TON_RATE_FETCHER.py your_user@your_vps_ip:/opt/bot/ton_rate_fetcher.py
```

---

### Шаг 4: Обновить `api_server.py`

**4.1 Добавить импорты в начало файла:**
```python
from ton_rate_fetcher import get_ton_fetcher, init_ton_fetcher, stop_ton_fetcher
```

**4.2 Добавить эндпоинты из `PART2_API_ENDPOINTS.py`:**

Скопировать из файла `PART2_API_ENDPOINTS.py` следующие функции:
- `get_ton_rate()` — строки 15-56
- `sync_all_data()` — строки 62-166
- `validate_ton_price()` — строки 172-222
- `extract_user_id_from_init_data()` — строки 229-250

Вставить их в `api_server.py` перед строкой `if __name__ == '__main__':`.

**4.3 Добавить запуск фонового воркера:**

Перед `app.run()` добавить:
```python
@app.before_first_request
def startup():
    import asyncio
    asyncio.create_task(init_ton_fetcher())
    logger.info("TON rate fetcher started")

@app.teardown_appcontext
def shutdown(exception=None):
    stop_ton_fetcher()
```

**4.4 Обновить существующие эндпоинты `/api/pay_balance` и `/api/topup`:**

В логике обработки TON-платежей заменить:
```python
# БЫЛО:
TON_RATE = 84

# СТАЛО:
fetcher = get_ton_fetcher()
TON_RATE = fetcher.get_current_rate() or 84
```

---

### Шаг 5: Перезапустить API-сервер

```bash
# Остановить текущий процесс
pkill -f api_server.py

# Запустить заново
nohup python3 api_server.py > api_server.log 2>&1 &
```

**Проверка:**
```bash
tail -f api_server.log
# Должна появиться строка: "TON rate fetcher started"
# Через 30 секунд: "✓ TON rate updated: X.XX RUB"
```

---

### Шаг 6: Тестирование эндпоинтов

**6.1 Проверить получение курса TON:**
```bash
curl -X GET http://localhost:5000/api/ton_rate
```

Ожидается:
```json
{
  "ok": true,
  "rate": 86.5,
  "rate_raw": 84.4,
  "spread_percent": 2.5,
  "last_update": "2026-12-04T10:30:00",
  "cache_age_sec": 15.2
}
```

**6.2 Проверить валидацию цены:**
```bash
curl -X POST http://localhost:5000/api/validate_ton_price \
  -H "Content-Type: application/json" \
  -d '{
    "initData": "user=%7B%22id%22%3A123456%7D",
    "amount_rub": 100,
    "client_quoted_ton": 1.15,
    "max_variance_percent": 5
  }'
```

Ожидается:
```json
{
  "ok": true,
  "valid": true,
  "current_ton_amount": 1.16,
  "variance_percent": 0.86,
  "server_rate": 86.2
}
```

---

## ⚙️ Настройка параметров (опционально)

### Изменить защитный спред (маржу)

**В базе данных:**
```bash
sqlite3 wujje.db "UPDATE ton_rate_config SET spread_percent = 3.0 WHERE id = 1;"
```

**В файле `ton_rate_fetcher.py` (строка 20):**
```python
SAFE_SPREAD_PERCENT = 3.0  # было 2.5
```

### Изменить интервал обновления курса

**В `ton_rate_fetcher.py` (строка 19):**
```python
FETCH_INTERVAL_SEC = 60  # было 30 (секунд)
```

---

## 🧪 Проверка работы живого курса на фронте

1. Открыть веб-приложение в Telegram
2. Открыть консоль DevTools (если доступно)
3. Проверить логи:
   ```
   TON rate updated { rate: 86.5, rate_raw: 84.4, spread: 2.5 }
   ```
4. Открыть модалку оплаты любого товара
5. Цена в TON должна пересчитаться по текущему курсу
6. При попытке оплаты через TON Connect:
   - Должна появиться строка "Проверка курса..."
   - Если курс устарел/изменился >5% → ошибка с предложением обновить

---

## 📊 Мониторинг курса TON

### Проверить историю курса в базе:
```bash
sqlite3 wujje.db "SELECT rate_rub, rate_with_spread, fetched_at FROM ton_rates ORDER BY id DESC LIMIT 10;"
```

### Проверить текущий курс из кода Python:
```python
from ton_rate_fetcher import get_ton_fetcher

fetcher = get_ton_fetcher()
rate = fetcher.get_current_rate()
info = fetcher.get_rate_info()

print(f"Current TON rate: {rate} RUB")
print(f"Rate info: {info}")
```

---

## ⚠️ Возможные ошибки и решения

### Ошибка: "No module named 'aiohttp'"
```bash
pip3 install aiohttp
```

### Ошибка: "Table ton_rates already exists"
Миграция уже применена — пропустить Шаг 2.

### Ошибка: "All TON rate sources failed"
- Проверить доступность API источников (CoinGecko, OKX, Bybit)
- Временно отключить файрволл/прокси:
  ```bash
  curl https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub
  ```

### Курс не обновляется на фронте
1. Проверить, что API-сервер отвечает на `/api/ton_rate`
2. Проверить CORS-заголовки в `api_server.py`:
   ```python
   @app.after_request
   def after_request(response):
       response.headers.add('Access-Control-Allow-Origin', '*')
       return response
   ```
3. Проверить консоль браузера на ошибки сети

---

## ✅ Чеклист готовности Части 2А

- [ ] SQL-миграция применена (`ton_rates`, `ton_rate_config` созданы)
- [ ] Файл `ton_rate_fetcher.py` скопирован в `/opt/bot/`
- [ ] Эндпоинты добавлены в `api_server.py`
- [ ] Фоновый воркер запускается при старте (`init_ton_fetcher`)
- [ ] API-сервер перезапущен
- [ ] Эндпоинт `/api/ton_rate` возвращает актуальный курс
- [ ] Эндпоинт `/api/validate_ton_price` работает корректно
- [ ] На фронте цены в TON пересчитываются каждые 30 секунд
- [ ] При оплате TON Connect валидация курса срабатывает
- [ ] Логи показывают "✓ TON rate updated" каждые 30-60 секунд

---

**Автор:** Claude Sonnet 5.5  
**Дата:** 2026-12-04  
**Версия:** PART 2A — Live TON Rate Integration
