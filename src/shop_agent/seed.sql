BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_kop INTEGER NOT NULL CHECK (price_kop >= 0)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'delivered', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS order_items (
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_kop INTEGER NOT NULL CHECK (unit_price_kop >= 0),
    PRIMARY KEY (order_id, product_id)
);

INSERT INTO customers (id, name, city) VALUES
    (1, 'Анна Волкова', 'Екатеринбург'),
    (2, 'Илья Серов', 'Казань'),
    (3, 'Ольга Орлова', 'Москва'),
    (4, 'Павел Рябов', 'Екатеринбург'),
    (5, 'Мария Котова', 'Казань'),
    (6, 'Сергей Белов', 'Москва')
ON CONFLICT (id) DO NOTHING;

INSERT INTO products (id, name, category, price_kop) VALUES
    (1, 'Кружка', 'Дом', 65000),
    (2, 'Настольная лампа', 'Дом', 240000),
    (3, 'Рюкзак', 'Аксессуары', 320000),
    (4, 'Бутылка для воды', 'Аксессуары', 110000),
    (5, 'Блокнот', 'Канцтовары', 48000),
    (6, 'Набор ручек', 'Канцтовары', 72000)
ON CONFLICT (id) DO NOTHING;

INSERT INTO orders (id, customer_id, order_date, status) VALUES
    (1, 1, '2026-01-03', 'delivered'),
    (2, 2, '2026-01-08', 'paid'),
    (3, 3, '2026-01-12', 'cancelled'),
    (4, 4, '2026-01-17', 'delivered'),
    (5, 5, '2026-01-22', 'pending'),
    (6, 1, '2026-01-27', 'paid'),
    (7, 6, '2026-02-02', 'delivered'),
    (8, 3, '2026-02-07', 'paid'),
    (9, 2, '2026-02-11', 'delivered'),
    (10, 4, '2026-02-14', 'pending'),
    (11, 5, '2026-02-21', 'cancelled'),
    (12, 6, '2026-02-26', 'delivered')
ON CONFLICT (id) DO NOTHING;

INSERT INTO order_items (order_id, product_id, quantity, unit_price_kop) VALUES
    (1, 1, 2, 60000),
    (1, 5, 1, 48000),
    (2, 3, 1, 320000),
    (2, 4, 1, 100000),
    (3, 2, 1, 240000),
    (4, 2, 1, 225000),
    (4, 6, 2, 72000),
    (5, 5, 3, 48000),
    (6, 1, 1, 65000),
    (7, 3, 2, 310000),
    (8, 4, 2, 110000),
    (8, 5, 2, 45000),
    (9, 2, 1, 240000),
    (10, 3, 1, 320000),
    (11, 1, 1, 65000),
    (12, 5, 1, 48000),
    (12, 6, 1, 72000)
ON CONFLICT (order_id, product_id) DO NOTHING;

COMMIT;
