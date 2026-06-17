import sys
import os
import time
import importlib.util
import sqlite3
from datetime import datetime, timedelta

# ================== ПРОВЕРКА PSUTIL ==================
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False
    print("⚠️  psutil не установлен. Замеры памяти недоступны. (pip install psutil)")

# ================== ПОДКЛЮЧЕНИЕ PYTQT ==================
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QDate

# ================== АВТОМАТИЧЕСКИЙ ПОИСК ОСНОВНОГО МОДУЛЯ ==================
def find_main_module():
    """
    Ищет в папке, где находится этот скрипт, файл .py,
    содержащий классы Database и ShopApp.
    Возвращает путь к файлу или None, если не найден.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    for f in os.listdir(script_dir):
        if f.endswith('.py') and f != os.path.basename(__file__):
            full_path = os.path.join(script_dir, f)
            try:
                with open(full_path, 'r', encoding='utf-8') as src:
                    content = src.read()
                    if 'class Database' in content and 'class ShopApp' in content:
                        candidates.append(full_path)
            except:
                pass
    if not candidates:
        return None
    # Если нашлось несколько, берём первый (можно уточнить)
    return candidates[0]

def import_main_module(file_path):
    """Загружает модуль по указанному пути."""
    spec = importlib.util.spec_from_file_location("main_module", file_path)
    main_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main_module)
    return main_module

# ================== ЗАГЛУШКА ДЛЯ ПАМЯТИ ==================
def measure_memory_fallback():
    return 0.0

# ================== КЛАСС ТЕСТИРОВАНИЯ ==================
class PerformanceTest:
    def __init__(self, main_module, db_path="test_shop.db"):
        self.main_module = main_module
        self.db_path = db_path
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.db = main_module.Database(db_path)
        self.shop = main_module.ShopApp()
        self.product_tab = self.shop.product_tab
        self.category_tab = self.shop.category_tab
        self.order_tab = self.shop.order_tab
        self.report_tab = self.shop.report_tab

        # Отключаем обновления для ускорения
        self._disable_updates(self.shop)
        self.results = []

    def _disable_updates(self, widget):
        widget.setUpdatesEnabled(False)
        for child in widget.children():
            if hasattr(child, 'setUpdatesEnabled'):
                child.setUpdatesEnabled(False)

    def _enable_updates(self, widget):
        widget.setUpdatesEnabled(True)
        for child in widget.children():
            if hasattr(child, 'setUpdatesEnabled'):
                child.setUpdatesEnabled(True)

    def measure_memory(self):
        if HAS_PSUTIL:
            process = psutil.Process(os.getpid())
            return process.memory_info().rss / (1024 * 1024)
        return 0.0

    def run_test(self, name, func, *args, **kwargs):
        print(f"▶ {name}...", end=' ', flush=True)
        mem_before = self.measure_memory()
        start_time = time.perf_counter()
        try:
            result = func(*args, **kwargs)
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            result = None
        end_time = time.perf_counter()
        mem_after = self.measure_memory()
        duration = end_time - start_time
        mem_delta = mem_after - mem_before
        self.results.append({
            'name': name,
            'duration': duration,
            'mem_delta': mem_delta,
            'mem_peak': mem_after,
            'result': result
        })
        if HAS_PSUTIL:
            print(f"{duration:.3f} с, память: {mem_delta:+.2f} МБ (пик: {mem_after:.2f} МБ)")
        else:
            print(f"{duration:.3f} с")

    # ---------- ТЕСТЫ ----------
    def setup_data(self, num_categories=100, num_products=1000):
        print(f"Генерация {num_categories} категорий и {num_products} товаров...")
        self.db.execute("DELETE FROM order_items")
        self.db.execute("DELETE FROM orders")
        self.db.execute("DELETE FROM products")
        self.db.execute("DELETE FROM categories")
        self.db.execute("DELETE FROM sqlite_sequence")

        cat_ids = []
        for i in range(1, num_categories + 1):
            self.db.execute(
                "INSERT INTO categories (name, description) VALUES (?, ?)",
                (f"Категория {i}", f"Описание {i}")
            )
            row = self.db.fetch_one("SELECT last_insert_rowid() as id")
            cat_ids.append(row['id'])

        for i in range(1, num_products + 1):
            article = f"ART{i:06d}"
            name = f"Товар {i}"
            price = round(100 + (i % 1000) * 0.5, 2)
            quantity = i % 100 + 1
            cat_id = cat_ids[i % len(cat_ids)] if cat_ids else None
            self.db.execute(
                """INSERT INTO products (article, name, description, price, quantity, category_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (article, name, f"Описание {i}", price, quantity, cat_id)
            )
        print("✅ Данные готовы.")

    def test_refresh_products(self):
        self.product_tab.refresh_products()

    def test_refresh_products_with_filter(self):
        self.product_tab.search_edit.setText("Товар 500")
        self.product_tab.refresh_products()
        self.product_tab.search_edit.clear()

    def test_refresh_products_with_category(self):
        cats = self.db.fetch_all("SELECT id FROM categories LIMIT 1")
        if cats:
            cat_id = cats[0]['id']
            idx = self.product_tab.category_filter.findData(cat_id)
            if idx >= 0:
                self.product_tab.category_filter.setCurrentIndex(idx)
                self.product_tab.refresh_products()
                self.product_tab.category_filter.setCurrentIndex(0)

    def test_create_orders(self, num_orders=100, items_per_order=3):
        products = self.db.fetch_all("SELECT id, price, quantity FROM products WHERE quantity > 0")
        if not products:
            print("Нет товаров для заказов")
            return
        import random
        for o in range(num_orders):
            customer = f"Клиент {o}"
            phone = f"+7-{o:010d}"
            self.db.begin()
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, customer_phone, status, total_amount) VALUES (?, ?, 'NEW', 0)",
                (customer, phone),
                commit=False
            )
            order_id = cursor.lastrowid
            total = 0.0
            chosen = random.sample(products, min(items_per_order, len(products)))
            for prod in chosen:
                qty = random.randint(1, min(10, prod['quantity']))
                if prod['quantity'] < qty:
                    continue
                self.db.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?,?,?,?)",
                    (order_id, prod['id'], qty, prod['price']),
                    commit=False
                )
                self.db.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE id = ?",
                    (qty, prod['id']),
                    commit=False
                )
                total += prod['price'] * qty
            self.db.execute("UPDATE orders SET total_amount = ? WHERE id = ?", (total, order_id), commit=False)
            self.db.commit()
        self.order_tab.refresh_orders()

    def test_change_order_status(self, num_orders=50):
        orders = self.db.fetch_all(
            "SELECT id, status FROM orders WHERE status NOT IN ('DELIVERED','CANCELLED') LIMIT ?",
            (num_orders,)
        )
        for order in orders:
            order_id = order['id']
            new_status = "PROCESSING"
            try:
                self.db.begin()
                self.db.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id), commit=False)
                self.db.commit()
            except:
                self.db.rollback()
        orders_cancel = self.db.fetch_all("SELECT id FROM orders WHERE status='NEW' LIMIT ?", (num_orders//2,))
        for order in orders_cancel:
            order_id = order['id']
            try:
                self.db.begin()
                items = self.db.fetch_all("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,))
                for it in items:
                    self.db.execute(
                        "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                        (it['quantity'], it['product_id']),
                        commit=False
                    )
                self.db.execute("UPDATE orders SET status = 'CANCELLED' WHERE id = ?", (order_id,), commit=False)
                self.db.commit()
            except:
                self.db.rollback()
        self.order_tab.refresh_orders()

    def test_report_stock(self):
        self.report_tab.report_type.setCurrentIndex(0)
        self.report_tab.generate_report()

    def test_report_orders_period(self):
        self.report_tab.report_type.setCurrentIndex(1)
        from_date = QDate.currentDate().addDays(-90)
        to_date = QDate.currentDate()
        self.report_tab.date_from.setDate(from_date)
        self.report_tab.date_to.setDate(to_date)
        self.report_tab.generate_report()

    # ---------- ЗАПУСК ВСЕХ ТЕСТОВ ----------
    def run_all(self, num_categories=100, num_products=1000, num_orders=100):
        self.run_test("Подготовка данных", self.setup_data, num_categories, num_products)
        self.run_test("Обновление списка товаров", self.test_refresh_products)
        self.run_test("Фильтр по строке", self.test_refresh_products_with_filter)
        self.run_test("Фильтр по категории", self.test_refresh_products_with_category)
        self.run_test(f"Создание {num_orders} заказов", self.test_create_orders, num_orders, 3)
        self.run_test(f"Изменение статусов {num_orders} заказов", self.test_change_order_status, num_orders)
        self.run_test("Отчёт по остаткам", self.test_report_stock)
        self.run_test("Отчёт по заказам за период", self.test_report_orders_period)
        self.print_results()

    def print_results(self):
        print("\n" + "="*80)
        print("РЕЗУЛЬТАТЫ ТЕСТИРОВАНИЯ".center(80))
        print("="*80)
        if HAS_PSUTIL:
            print(f"{'Тест':<40} {'Время (с)':>12} {'Память (МБ)':>12} {'Пик (МБ)':>12}")
            print("-"*80)
            for res in self.results:
                print(f"{res['name']:<40} {res['duration']:12.3f} {res['mem_delta']:12.2f} {res['mem_peak']:12.2f}")
        else:
            print(f"{'Тест':<40} {'Время (с)':>12}")
            print("-"*55)
            for res in self.results:
                print(f"{res['name']:<40} {res['duration']:12.3f}")

# ================== ТОЧКА ВХОДА ==================
if __name__ == "__main__":
    # Определяем путь к основному файлу
    main_path = find_main_module()
    if main_path is None:
        print("❌ Не найден файл с классами Database и ShopApp.")
        print("   Убедитесь, что ваш основной файл лежит в той же папке, что и этот скрипт.")
        print("   Или укажите путь явно через параметр --main.")
        # Попробуем прочитать аргументы командной строки
        if '--main' in sys.argv:
            idx = sys.argv.index('--main')
            if idx + 1 < len(sys.argv):
                main_path = sys.argv[idx+1]
                print(f"   Использую указанный путь: {main_path}")
        if main_path is None:
            sys.exit(1)

    print(f"📂 Основной файл: {main_path}")
    main_mod = import_main_module(main_path)

    # Парсим остальные аргументы (число категорий, товаров, заказов)
    import argparse
    parser = argparse.ArgumentParser(description="Тестирование производительности")
    parser.add_argument("--categories", type=int, default=100, help="Количество категорий")
    parser.add_argument("--products", type=int, default=1000, help="Количество товаров")
    parser.add_argument("--orders", type=int, default=100, help="Количество заказов")
    parser.add_argument("--db", type=str, default="test_shop.db", help="Тестовая база")
    args, unknown = parser.parse_known_args()

    if os.path.exists(args.db):
        os.remove(args.db)

    tester = PerformanceTest(main_mod, args.db)
    tester.run_all(
        num_categories=args.categories,
        num_products=args.products,
        num_orders=args.orders
    )