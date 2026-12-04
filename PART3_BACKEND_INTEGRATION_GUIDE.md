# PART 3: Backend Integration Guide — Recipients & Order Details

## 📋 Обзор

Часть 3 добавляет:
1. **Частые получатели** — сохранение и быстрый выбор получателей с метаданными
2. **Повтор заказа** — кнопка "Повторить" в истории заказов
3. **Расширенный чек** — детали доставки (delivery_proof, delivered_at, delivery_status)

---

## 🛠️ Шаг 1: Применить SQL-миграцию

На VPS (/opt/bot):

```bash
cd /opt/bot
sqlite3 wujje.db < /path/to/PART3_BACKEND_MIGRATION.sql
```

Это создаст:
- Таблицу `frequent_recipients` — хранение получателей
- Индекс для быстрого поиска по user_id
- Колонки `delivery_proof`, `delivered_at`, `delivery_status` в таблице `orders` (если их ещё нет)

**⚠️ ВАЖНО:** Если таблица `orders` уже имеет колонки delivery_*, пропустите ALTER TABLE команды в миграции.

Проверка:

```bash
sqlite3 wujje.db "PRAGMA table_info(frequent_recipients);"
sqlite3 wujje.db "PRAGMA table_info(orders);"
```

---

## 🛠️ Шаг 2: Добавить API-эндпоинты

Скопируйте код из `PART3_API_ENDPOINTS.py` в `/opt/bot/api_server.py`.

**Новые эндпоинты:**

### 1. Сохранить получателя
```http
POST /api/recipients/save
Content-Type: application/json

{
  "user_id": 123456,
  "username": "@durov",
  "recipient_type": "telegram",
  "display_name": "Pavel Durov",
  "avatar": "PD"
}
```

**Ответ:** `{"success": true, "message": "Recipient saved"}`

---

### 2. Получить список получателей
```http
GET /api/recipients/list?user_id=123456&limit=10
```

**Ответ:**
```json
{
  "recipients": [
    {
      "username": "@durov",
      "recipient_type": "telegram",
      "display_name": "Pavel Durov",
      "avatar": "PD",
      "use_count": 5,
      "last_used_at": "2026-12-04T15:30:00"
    }
  ]
}
```

---

### 3. Получить детали заказа
```http
GET /api/orders/<order_id>?user_id=123456
```

**Ответ:**
```json
{
  "order": {
    "id": 42,
    "item_label": "100 Stars",
    "target": "@durov",
    "quantity": 1,
    "price_rub": 100,
    "status": "paid",
    "delivery_status": "delivered",
    "delivery_proof": "Code: ABC123XYZ",
    "delivered_at": "2026-12-04T15:45:00",
    "created_at": "2026-12-04T15:30:00"
  }
}
```

---

### 4. Обновить статус доставки (admin/bot)
```http
POST /api/orders/<order_id>/delivery
Content-Type: application/json

{
  "delivery_status": "delivered",
  "delivery_proof": "Code: ABC123XYZ",
  "delivered_at": "2026-12-04T15:45:00"
}
```

**Ответ:** `{"success": true, "message": "Delivery status updated"}`

---

### 5. Синхронизация заказов с деталями доставки
```http
GET /api/orders/sync?user_id=123456&limit=50
```

**Ответ:** Массив заказов с полными деталями доставки.

---

## 🛠️ Шаг 3: Перезапустить API-сервер

```bash
# Если используется systemd:
sudo systemctl restart wujje-api

# Или вручную:
pkill -f api_server.py
cd /opt/bot
python3 api_server.py &
```

Проверка логов:

```bash
tail -f /opt/bot/api_server.log
```

---

## 🧪 Шаг 4: Тестирование

### Тест 1: Сохранение получателя

```bash
curl -X POST http://localhost:5000/api/recipients/save \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": 123456,
    "username": "@testuser",
    "recipient_type": "telegram",
    "display_name": "Test User",
    "avatar": "TU"
  }'
```

**Ожидается:** `{"success": true, "message": "Recipient saved"}`

---

### Тест 2: Получение получателей

```bash
curl http://localhost:5000/api/recipients/list?user_id=123456
```

**Ожидается:** JSON с массивом recipients

---

### Тест 3: Обновление доставки заказа

```bash
curl -X POST http://localhost:5000/api/orders/1/delivery \
  -H "Content-Type: application/json" \
  -d '{
    "delivery_status": "delivered",
    "delivery_proof": "Code: TEST123XYZ"
  }'
```

**Ожидается:** `{"success": true, "message": "Delivery status updated"}`

---

### Тест 4: Получение деталей заказа

```bash
curl http://localhost:5000/api/orders/1?user_id=123456
```

**Ожидается:** JSON с полной информацией о заказе

---

## 🔄 Шаг 5: Интеграция с существующим бэкендом

### Если у вас уже есть `/api/sync_all`:

Расширьте существующий эндпоинт, чтобы возвращать delivery_* поля:

```python
@app.route('/api/sync_all', methods=['POST'])
def sync_all():
    data = request.get_json()
    user_id = data.get('user_id')

    # ... existing balance sync ...

    # Enhanced orders sync with delivery details
    cursor.execute('''
        SELECT id, item_id, item_label, target, quantity,
               price_rub, price_ton, payment_method, status,
               delivery_status, delivery_proof, delivered_at,
               created_at, paid_at, updated_at
        FROM orders
        WHERE user_id = ?
        ORDER BY created_at DESC
        LIMIT 50
    ''', (user_id,))

    orders = [dict(row) for row in cursor.fetchall()]

    return jsonify({
        'balance_rub': balance,
        'orders': orders,
        'ton_rate': get_latest_ton_rate()  # From PART 2A
    })
```

---

## 📊 Схема данных

### Таблица: frequent_recipients

| Колонка        | Тип       | Описание                              |
|----------------|-----------|---------------------------------------|
| id             | INTEGER   | Primary key                           |
| user_id        | INTEGER   | Telegram user_id владельца            |
| username       | TEXT      | @username или Steam login             |
| recipient_type | TEXT      | 'telegram', 'steam', 'other'          |
| display_name   | TEXT      | Отображаемое имя                      |
| avatar         | TEXT      | 2-буквенный аватар или URL            |
| use_count      | INTEGER   | Количество использований              |
| last_used_at   | TIMESTAMP | Дата последнего использования         |
| created_at     | TIMESTAMP | Дата создания                         |

### Расширенная таблица: orders (новые колонки)

| Колонка          | Тип       | Описание                              |
|------------------|-----------|---------------------------------------|
| delivery_status  | TEXT      | 'pending', 'processing', 'delivered', 'failed' |
| delivery_proof   | TEXT      | Код, ссылка или доказательство выдачи |
| delivered_at     | TIMESTAMP | Дата и время доставки                 |

---

## ✅ Чеклист готовности бэкенда

- [ ] SQL-миграция применена (`sqlite3 wujje.db < PART3_BACKEND_MIGRATION.sql`)
- [ ] Таблица `frequent_recipients` создана
- [ ] Колонки `delivery_*` добавлены в `orders` (или уже были)
- [ ] API-эндпоинты добавлены в `api_server.py`
- [ ] API-сервер перезапущен
- [ ] Тест `/api/recipients/save` успешен
- [ ] Тест `/api/recipients/list` возвращает данные
- [ ] Тест `/api/orders/<id>/delivery` работает
- [ ] Тест `/api/orders/sync` возвращает расширенные данные
- [ ] Логи API-сервера не показывают ошибок
- [ ] Фронтенд синхронизируется с новыми эндпоинтами

---

## 🚨 Troubleshooting

### Ошибка: "table orders has no column named delivery_proof"

**Решение:** Вручную добавьте колонки:

```bash
sqlite3 /opt/bot/wujje.db
```

```sql
ALTER TABLE orders ADD COLUMN delivery_proof TEXT;
ALTER TABLE orders ADD COLUMN delivered_at TIMESTAMP;
ALTER TABLE orders ADD COLUMN delivery_status TEXT DEFAULT 'pending';
```

---

### Ошибка: "UNIQUE constraint failed: frequent_recipients.user_id, username"

**Решение:** Это нормально — означает, что получатель уже сохранён. Вместо INSERT произойдёт UPDATE с увеличением use_count.

---

### Получатели не синхронизируются с фронтендом

**Проверка:**
1. Откройте консоль браузера (F12)
2. Перейдите на вкладку Network
3. Отправьте заказ
4. Проверьте запрос `POST /api/recipients/save`
5. Убедитесь, что ответ 200 OK

**Если 404 или 500:**
- Проверьте, что API-сервер запущен (`ps aux | grep api_server.py`)
- Проверьте логи (`tail -f /opt/bot/api_server.log`)

---

## 📝 Дополнительные рекомендации

### Автоматическое сохранение получателей

Добавьте в бизнес-логику создания заказа:

```python
# При создании нового заказа:
if order.status == 'paid':
    # Save recipient automatically
    save_frequent_recipient(
        user_id=order.user_id,
        username=order.target,
        recipient_type='telegram'  # или определить автоматически
    )
```

### Webhook для обновления статуса доставки

Если у вас есть внешний сервис выдачи (например, бот-раздатчик):

```python
# When delivery is complete, call:
requests.post(
    f'http://localhost:5000/api/orders/{order_id}/delivery',
    json={
        'delivery_status': 'delivered',
        'delivery_proof': f'Code: {gift_code}',
        'delivered_at': datetime.now().isoformat()
    }
)
```

---

## 🎯 Следующие шаги после деплоя

1. Проверить, что фронтенд корректно отправляет запросы на новые эндпоинты
2. Создать тестовый заказ и убедиться, что получатель сохраняется
3. Обновить статус доставки через админ-панель
4. Проверить, что кнопка "Повторить" работает
5. Мониторить логи API-сервера первые 24 часа

---

**Финальный деплой:** 2026-12-04  
**Версия:** PART 3 (Recipients & Order Details)  
**Автор:** Claude (Anthropic)
