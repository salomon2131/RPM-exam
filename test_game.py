import sqlite3
import unittest
from datetime import datetime, timedelta

# ---------- КЛАСС БАЗЫ ДАННЫХ (полная копия из вашего проекта) ----------
class Database:
    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.connection = None
        self._init_db()

    def _init_db(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT
            );
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                price DECIMAL(10,2) NOT NULL CHECK (price >= 0),
                quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                category_id INTEGER,
                FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                customer_phone TEXT,
                order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'NEW' CHECK (status IN ('NEW','PROCESSING','SHIPPED','DELIVERED','CANCELLED')),
                total_amount DECIMAL(10,2) DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                price_at_order DECIMAL(10,2) NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
            CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
        """)
        conn.commit()

    def get_connection(self):
        if self.connection is None:
            self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
            self.connection.row_factory = sqlite3.Row
        return self.connection

    def execute(self, query, params=(), commit=True):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        if commit:
            conn.commit()
        return cursor

    def fetch_all(self, query, params=()):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()

    def fetch_one(self, query, params=()):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchone()

    def begin(self):
        self.get_connection().execute("BEGIN TRANSACTION")

    def commit(self):
        self.get_connection().commit()

    def rollback(self):
        self.get_connection().rollback()


# ---------- НАБОР ТЕСТОВ (12 штук) ----------
class TestShopSystem(unittest.TestCase):
    def setUp(self):
        """Создаёт временную БД в памяти и заполняет тестовыми данными."""
        self.db = Database()
        self._populate_test_data()

    def _populate_test_data(self):
        self.db.execute("INSERT INTO categories (name) VALUES (?)", ("Электроника",))
        self.db.execute("INSERT INTO categories (name) VALUES (?)", ("Книги",))
        self.db.execute(
            "INSERT INTO products (article, name, price, quantity, category_id) "
            "VALUES (?, ?, ?, ?, ?)",
            ("A001", "Смартфон", 50000, 10, 1)
        )
        self.db.execute(
            "INSERT INTO products (article, name, price, quantity, category_id) "
            "VALUES (?, ?, ?, ?, ?)",
            ("B001", "Война и мир", 500, 20, 2)
        )

    # --- Тесты категорий ---
    def test_add_category(self):
        self.db.execute("INSERT INTO categories (name) VALUES (?)", ("Мебель",))
        count = self.db.fetch_one("SELECT COUNT(*) as cnt FROM categories")['cnt']
        self.assertEqual(count, 3)

    def test_duplicate_category(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO categories (name) VALUES (?)", ("Электроника",))

    def test_delete_category_with_products(self):
        products = self.db.fetch_all("SELECT id FROM products WHERE category_id = 1")
        self.assertTrue(len(products) > 0)
        self.db.execute("DELETE FROM categories WHERE id = 1")
        rows = self.db.fetch_all("SELECT category_id FROM products WHERE id IN (1,2)")
        for row in rows:
            self.assertIsNone(row['category_id'])

    # --- Тесты товаров ---
    def test_add_product(self):
        self.db.execute(
            "INSERT INTO products (article, name, price, quantity) VALUES (?, ?, ?, ?)",
            ("C001", "Пылесос", 15000, 5)
        )
        count = self.db.fetch_one("SELECT COUNT(*) as cnt FROM products")['cnt']
        self.assertEqual(count, 3)

    def test_unique_article(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO products (article, name, price, quantity) VALUES (?, ?, ?, ?)",
                ("A001", "Другой", 1000, 1)
            )

    def test_negative_price(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO products (article, name, price, quantity) VALUES (?, ?, ?, ?)",
                ("NEG", "Отриц", -100, 1)
            )

    # --- Тесты заказов ---
    def test_create_order(self):
        self.db.begin()
        try:
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, status, total_amount) VALUES (?, 'NEW', 0)",
                ("Иван",),
                commit=False
            )
            order_id = cursor.lastrowid
            prod = self.db.fetch_one("SELECT price, quantity FROM products WHERE id = 1")
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?, ?, ?, ?)",
                (order_id, 1, 2, prod['price']),
                commit=False
            )
            self.db.execute(
                "UPDATE products SET quantity = quantity - 2 WHERE id = 1",
                commit=False
            )
            total = prod['price'] * 2
            self.db.execute("UPDATE orders SET total_amount = ? WHERE id = ?", (total, order_id), commit=False)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        prod = self.db.fetch_one("SELECT quantity FROM products WHERE id = 1")
        self.assertEqual(prod['quantity'], 8)
        order = self.db.fetch_one("SELECT total_amount FROM orders WHERE id = ?", (order_id,))
        self.assertEqual(order['total_amount'], 100000)

    def test_insufficient_stock(self):
        self.db.begin()
        try:
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, status, total_amount) VALUES (?, 'NEW', 0)",
                ("Тест",),
                commit=False
            )
            order_id = cursor.lastrowid
            prod = self.db.fetch_one("SELECT price, quantity FROM products WHERE id = 1")
            if prod['quantity'] < 100:
                raise ValueError("Недостаточно товара")
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?, ?, ?, ?)",
                (order_id, 1, 100, prod['price']),
                commit=False
            )
            self.db.execute("UPDATE products SET quantity = quantity - 100 WHERE id = 1", commit=False)
            self.db.commit()
        except ValueError:
            self.db.rollback()
        prod = self.db.fetch_one("SELECT quantity FROM products WHERE id = 1")
        self.assertEqual(prod['quantity'], 10)

    def test_cancel_order_restores_stock(self):
        # Создаём заказ
        self.db.begin()
        try:
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, status, total_amount) VALUES (?, 'NEW', 0)",
                ("Тест",),
                commit=False
            )
            order_id = cursor.lastrowid
            prod = self.db.fetch_one("SELECT price, quantity FROM products WHERE id = 1")
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?, ?, ?, ?)",
                (order_id, 1, 2, prod['price']),
                commit=False
            )
            self.db.execute("UPDATE products SET quantity = quantity - 2 WHERE id = 1", commit=False)
            total = prod['price'] * 2
            self.db.execute("UPDATE orders SET total_amount = ? WHERE id = ?", (total, order_id), commit=False)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        before = self.db.fetch_one("SELECT quantity FROM products WHERE id = 1")['quantity']
        # Отменяем заказ
        self.db.begin()
        try:
            items = self.db.fetch_all("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,))
            for it in items:
                self.db.execute(
                    "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                    (it['quantity'], it['product_id']),
                    commit=False
                )
            self.db.execute("UPDATE orders SET status = 'CANCELLED' WHERE id = ?", (order_id,), commit=False)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        after = self.db.fetch_one("SELECT quantity FROM products WHERE id = 1")['quantity']
        self.assertEqual(after, before + 2)

    def test_delete_product_in_active_order(self):
        # Создаём заказ с товаром
        self.db.begin()
        try:
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, status, total_amount) VALUES (?, 'NEW', 0)",
                ("Тест",),
                commit=False
            )
            order_id = cursor.lastrowid
            prod = self.db.fetch_one("SELECT price, quantity FROM products WHERE id = 1")
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?, ?, ?, ?)",
                (order_id, 1, 1, prod['price']),
                commit=False
            )
            self.db.execute("UPDATE products SET quantity = quantity - 1 WHERE id = 1", commit=False)
            total = prod['price']
            self.db.execute("UPDATE orders SET total_amount = ? WHERE id = ?", (total, order_id), commit=False)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        # Попытка удалить товар должна вызвать ошибку внешнего ключа
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM products WHERE id = 1")
        # Проверяем, что товар остался
        prod = self.db.fetch_one("SELECT id FROM products WHERE id = 1")
        self.assertIsNotNone(prod)

    # --- Тесты фильтрации ---
    def test_search_by_name(self):
        rows = self.db.fetch_all("SELECT * FROM products WHERE name LIKE ?", ("%Смарт%",))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['article'], "A001")

    def test_filter_orders_by_date(self):
        today = datetime.now().strftime("%Y-%m-%d")
        old_date = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
        self.db.execute(
            "INSERT INTO orders (customer_name, order_date, status, total_amount) VALUES (?, ?, 'NEW', 100)",
            ("Сегодняшний", today + " 12:00:00")
        )
        self.db.execute(
            "INSERT INTO orders (customer_name, order_date, status, total_amount) VALUES (?, ?, 'NEW', 200)",
            ("Старый", old_date)
        )
        rows = self.db.fetch_all(
            "SELECT * FROM orders WHERE date(order_date) = ?",
            (today,)
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['customer_name'], "Сегодняшний")


# ---------- ЗАПУСК ТЕСТОВ ----------
if __name__ == "__main__":
    # Запускаем все тесты и выводим отчёт в консоль
    unittest.main(verbosity=2)