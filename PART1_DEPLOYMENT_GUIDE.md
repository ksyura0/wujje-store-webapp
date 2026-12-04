# ============================================================
# PART 1: IMPLEMENTATION CHECKLIST & DEPLOYMENT GUIDE
# ============================================================
# Wujje Store - Финансовая безопасность и защита от гонок
# Дата: 2026-12-04
# ============================================================

## 📋 КРАТКОЕ РЕЗЮМЕ ИЗМЕНЕНИЙ

### ✅ ВЫПОЛНЕНО В ФРОНТЕНДЕ (app.js)

1. **confirmTopupBtn** - защита от даблклика
   - Добавлена проверка `btn.dataset.requesting`
   - Добавлена обёртка `try-finally` для гарантированного сброса флага
   - Строки: 1878-1927

2. **payWithCryptoBtn** - защита от даблклика
   - Добавлена переменная `window.isPayingCrypto` для отслеживания
   - Добавлена обёртка `try-finally` с гарантированным сбросом
   - Добавлено восстановление состояния кнопки в `finally`
   - Строки: 2269-2328

### 📄 ГОТОВЫЕ ФАЙЛЫ ДЛЯ БЭКЕНДА

1. **PART1_BACKEND_MIGRATION.sql** (для VPS)
   - Добавляет колонки: delivery_status, delivery_proof, delivered_at, delivery_attempts, last_delivery_error
   - Добавляет ton_wallet, ton_connected_at в users
   - Создаёт таблицу balance_logs для аудита
   - Включает SQLite WAL + 5s timeout

2. **PART1_BACKEND_HELPERS.py** (для VPS)
   - `configure_sqlite()` - инициализация при старте
   - `deduct_balance_atomic()` - атомарное списание с транзакцией
   - `mark_order_delivering()` - защита от повторной отправки
   - `mark_order_delivered()` - запись delivery_proof
   - `mark_order_failed()` - логирование ошибок доставки
   - `get_order_delivery_status()` - получение статуса

---

## 🚀 ПОШАГОВОЕ ВНЕДРЕНИЕ НА VPS

### ЭТАП 1: МИГРАЦИЯ БД (требует стопа сервиса)

```bash
# 1. Создать резервную копию БД
cp /opt/bot/wujje.db /opt/bot/wujje.db.backup_part1_$(date +%Y%m%d_%H%M%S)

# 2. Остановить сервис
sudo systemctl stop tgbot.service

# 3. Применить миграцию
sqlite3 /opt/bot/wujje.db < PART1_BACKEND_MIGRATION.sql

# 4. Проверить результат
sqlite3 /opt/bot/wujje.db ".schema orders" | head -30

# 5. Убедиться, что новые колонки есть:
# delivery_status, delivery_proof, delivered_at, delivery_attempts, last_delivery_error
# ton_wallet, ton_connected_at
```

### ЭТАП 2: ОБНОВЛЕНИЕ КОДА (api_server.py)

```bash
# 1. Скопировать помощники (если нет общей папки)
cp PART1_BACKEND_HELPERS.py /opt/bot/

# 2. Отредактировать /opt/bot/api_server.py:
#    a) Добавить импорты в начало файла:
#       from PART1_BACKEND_HELPERS import (
#           configure_sqlite,
#           deduct_balance_atomic,
#           mark_order_delivering,
#           mark_order_delivered,
#           mark_order_failed,
#           get_order_delivery_status
#       )
#
#    b) В main блоке добавить:
#       if __name__ == '__main__':
#           configure_sqlite()  # <-- ЭТА СТРОКА
#           app.run(port=API_PORT, debug=False)
#
#    c) В endpoint /api/pay_balance заменить:
#       OLD: balance = get_user_balance(user_id)
#            if balance < amount: return error
#            update_balance(user_id, balance - amount)
#
#       NEW: result = deduct_balance_atomic(user_id, amount, f"purchase_order_{order_id}")
#            if not result['ok']:
#                return {'ok': False, 'error': result['error']}, 400

# 3. Проверить синтаксис
python3 -m py_compile /opt/bot/api_server.py
# Если ошибок нет → продолжить

# 4. Запустить сервис
sudo systemctl start tgbot.service

# 5. Проверить логи
journalctl -u tgbot.service -n 50 --no-pager
```

### ЭТАП 3: ОБНОВЛЕНИЕ КОДА (bot.py)

```bash
# 1. В /opt/bot/bot.py добавить импорты:
#    from PART1_BACKEND_HELPERS import (
#        mark_order_delivering,
#        mark_order_delivered,
#        mark_order_failed,
#        get_order_delivery_status
#    )
#
# 2. В функции _auto_deliver_stars() (или auto_deliver_nft):
#    
#    OLD:
#    async def auto_deliver():
#        result = await buy_stars_via_fragment(user_id, ...)
#        update_order_status(order_id, 'delivered')
#
#    NEW:
#    async def auto_deliver():
#        # Mark as delivering BEFORE Fragment call
#        if not mark_order_delivering(order_id):
#            logger.warning(f"Order already being delivered: {order_id}")
#            return False
#
#        # Call Fragment
#        result = await buy_stars_via_fragment(user_id, ...)
#
#        # Update with result
#        if result['ok']:
#            mark_order_delivered(order_id, result.get('tx_hash'))
#        else:
#            mark_order_failed(order_id, result.get('error'))

# 3. Проверить синтаксис
python3 -m py_compile /opt/bot/bot.py

# 4. Перезапустить сервис
sudo systemctl restart tgbot.service

# 5. Мониторить логи
sudo journalctl -u tgbot.service -f
```

---

## ✔️ ПРОВЕРОЧНЫЙ ЧЕКЛИСТ ПЕРЕД ЗАЛИВКОЙ

### Фронтенд (репозиторий)

- [ ] `git diff app.js` показывает правки в confirmTopupBtn (try-finally)
- [ ] `git diff app.js` показывает правки в payWithCryptoBtn (window.isPayingCrypto)
- [ ] `node --check app.js` проходит без ошибок (если Node.js установлен)
- [ ] Или просто откройте DevTools браузера и проверьте консоль на ошибки
- [ ] `git status` чистый, готов к commit

### Бэкенд на VPS

- [ ] Бэкап БД создан: `ls -lh /opt/bot/wujje.db.backup_*`
- [ ] Миграция применена без ошибок: `sqlite3 /opt/bot/wujje.db ".schema orders"` показывает новые колонки
- [ ] Таблица balance_logs создана: `sqlite3 /opt/bot/wujje.db "SELECT COUNT(*) FROM sqlite_master WHERE name='balance_logs';"`
- [ ] api_server.py исправлен: `grep -n "deduct_balance_atomic" /opt/bot/api_server.py` найдёт функцию
- [ ] bot.py исправлен: `grep -n "mark_order_delivering" /opt/bot/bot.py` найдёт функцию
- [ ] Синтаксис проверен:
  ```bash
  python3 -m py_compile /opt/bot/api_server.py
  python3 -m py_compile /opt/bot/bot.py
  ```
- [ ] Сервис запущен: `sudo systemctl status tgbot.service | grep Active`
- [ ] Нет ошибок в логах: `journalctl -u tgbot.service -n 20 | grep -i error` (не должно быть критических)

### Функциональное тестирование

- [ ] **Тест 1: Двойной клик на пополнение**
  - Быстро нажми кнопку "Пополнить" дважды
  - Ожидание: второе нажатие проигнорировано, одна заявка создана
  - Результат: ✓ Только одна заявка # в QR-коде

- [ ] **Тест 2: Двойной клик на оплату с TON**
  - Быстро нажми "Оплатить" дважды
  - Ожидание: второе нажатие проигнорировано
  - Результат: ✓ Кошелек попросил подпись один раз

- [ ] **Тест 3: Списание баланса (если API работает)**
  - Создай заказ со списанием баланса
  - Проверь в БД: `SELECT rub_balance FROM users WHERE user_id = ХХХ;`
  - Результат: ✓ Баланс уменьшился на сумму заказа

- [ ] **Тест 4: Доставка заказа не повторяется**
  - Мониторь логи доставки
  - Создай заказ, который должен быть доставлен
  - Проверь: `SELECT delivery_status, delivery_attempts FROM orders WHERE order_id = 'ХХХ';`
  - Результат: ✓ delivery_status = 'delivered', delivery_attempts = 1 (не 2+)

---

## 📊 ИЗМЕНЕНИЯ ПО ФАЙЛАМ

### Фронтенд
```
app.js (112 KB)
  Строки 1878-1927: confirmTopupBtn with try-finally
  Строки 2269-2328: payWithCryptoBtn with window.isPayingCrypto
  Общее изменение: +40 строк (защита от даблклика)
```

### Бэкенд (готовые файлы)
```
PART1_BACKEND_MIGRATION.sql
  - Схема БД + WAL + timeout
  - 180 строк

PART1_BACKEND_HELPERS.py
  - configure_sqlite()
  - deduct_balance_atomic() ← ГЛАВНАЯ
  - mark_order_delivering()
  - mark_order_delivered()
  - mark_order_failed()
  - get_order_delivery_status()
  - 350 строк готового кода
```

---

## 🔴 КРИТИЧЕСКИЕ МОМЕНТЫ

1. **Миграция БД**
   - ⚠️ Требует остановки сервиса
   - ✓ Есть бэкап для отката
   - ✓ Миграция идемпотентна (повторный запуск не навредит)

2. **Атомарность списания**
   - ⚠️ Если не заменить функцию deduct_balance_atomic() - остаются гонки
   - ✓ Функция готова, просто скопируй в api_server.py

3. **Delivery_status tracking**
   - ⚠️ Если забыть mark_order_delivering() - возможна повторная отправка
   - ✓ Функция готова, добавь в _auto_deliver_stars()

4. **Фронтенд защита**
   - ✓ Уже реализована в app.js
   - ✓ Работает локально без зависимостей от бэкенда

---

## 🔧 ЕСЛИ ЧТО-ТО СЛОМАЛОСЬ

### Быстрый откат БД
```bash
cp /opt/bot/wujje.db.backup_part1_* /opt/bot/wujje.db
sudo systemctl restart tgbot.service
```

### Быстрый откат фронтенда
```bash
git revert HEAD
git push origin main
```

### Проверить логи
```bash
# Последние 100 строк
journalctl -u tgbot.service -n 100 --no-pager

# В реальном времени
sudo journalctl -u tgbot.service -f

# Поиск ошибок
journalctl -u tgbot.service | grep -i "error\|fail\|exception"
```

---

## 📞 ПОДДЕРЖКА

Если после деплоя:
- БД не откатывается → восстанови из бэкапа `wujje.db.backup_part1_*`
- Код не компилируется → проверь синтаксис `python3 -m py_compile file.py`
- Сервис не стартует → посмотри `journalctl -u tgbot.service -n 50`
- Гонки всё ещё возможны → убедись, что используется `BEGIN IMMEDIATE`

---

**Дата:** 2026-12-04  
**PART:** 1 из 4  
**Статус:** ✅ ГОТОВО К ДЕПЛОЮ  
**Автор:** Backend Audit & Refactoring Toolkit
