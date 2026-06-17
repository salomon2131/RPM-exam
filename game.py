import sys
import sqlite3
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QTableWidget, QTableWidgetItem, QPushButton,
    QLineEdit, QLabel, QComboBox, QDialog, QFormLayout,
    QSpinBox, QDoubleSpinBox, QTextEdit, QMessageBox, QHeaderView,
    QDateEdit, QGroupBox, QFileDialog, QStatusBar, QInputDialog
)
from PyQt5.QtCore import Qt, QDate
from PyQt5.QtGui import QColor, QBrush

# ---------- БАЗА ДАННЫХ (с поддержкой транзакций) ----------
class Database:
    def __init__(self, db_path="shop.db"):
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
        """Выполняет запрос. Если commit=True, сразу фиксирует изменения."""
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

# ---------- ГЛАВНОЕ ОКНО ----------
class ShopApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.setWindowTitle("Учётная система интернет-магазина")
        self.setGeometry(100, 100, 1100, 750)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.product_tab = ProductTab(self.db)
        self.category_tab = CategoryTab(self.db)
        self.order_tab = OrderTab(self.db)
        self.report_tab = ReportTab(self.db)

        self.tabs.addTab(self.product_tab, "Товары")
        self.tabs.addTab(self.category_tab, "Категории")
        self.tabs.addTab(self.order_tab, "Заказы")
        self.tabs.addTab(self.report_tab, "Отчёты")

        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.update_status()
        self.tabs.currentChanged.connect(self.update_status)

    def update_status(self):
        prod_count = self.db.fetch_one("SELECT COUNT(*) as cnt FROM products")['cnt']
        order_count = self.db.fetch_one("SELECT COUNT(*) as cnt FROM orders")['cnt']
        self.statusBar.showMessage(f"Товаров: {prod_count}  |  Заказов: {order_count}")

# ---------- ВКЛАДКА КАТЕГОРИЙ ----------
class CategoryTab(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.init_ui()
        self.refresh()

    def init_ui(self):
        layout = QVBoxLayout()
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Название", "Описание"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_add = QPushButton("Добавить категорию")
        btn_edit = QPushButton("Редактировать")
        btn_delete = QPushButton("Удалить")
        btn_add.clicked.connect(self.add_category)
        btn_edit.clicked.connect(self.edit_category)
        btn_delete.clicked.connect(self.delete_category)
        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def refresh(self):
        rows = self.db.fetch_all("SELECT id, name, description FROM categories ORDER BY name")
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(r["description"] or ""))

    def add_category(self):
        dialog = CategoryDialog(self.db)
        if dialog.exec_():
            self.refresh()

    def edit_category(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите категорию.")
            return
        cat_id = int(self.table.item(row, 0).text())
        dialog = CategoryDialog(self.db, cat_id)
        if dialog.exec_():
            self.refresh()

    def delete_category(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите категорию.")
            return
        cat_id = int(self.table.item(row, 0).text())
        exists = self.db.fetch_one("SELECT id FROM products WHERE category_id = ? LIMIT 1", (cat_id,))
        if exists:
            QMessageBox.warning(self, "Ошибка", "Невозможно удалить категорию, так как есть товары, относящиеся к ней.")
            return
        reply = QMessageBox.question(self, "Подтверждение", "Удалить категорию?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
            self.refresh()

# ---------- ДИАЛОГ КАТЕГОРИИ ----------
class CategoryDialog(QDialog):
    def __init__(self, db, cat_id=None):
        super().__init__()
        self.db = db
        self.cat_id = cat_id
        self.setWindowTitle("Редактирование категории" if cat_id else "Новая категория")
        self.setModal(True)
        self.init_ui()
        if cat_id:
            self.load_data()

    def init_ui(self):
        layout = QFormLayout()
        self.name_edit = QLineEdit()
        self.desc_edit = QTextEdit()
        self.desc_edit.setMaximumHeight(80)
        layout.addRow("Название:", self.name_edit)
        layout.addRow("Описание:", self.desc_edit)

        btn_box = QHBoxLayout()
        btn_ok = QPushButton("Сохранить")
        btn_cancel = QPushButton("Отмена")
        btn_ok.clicked.connect(self.save)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_ok)
        btn_box.addWidget(btn_cancel)
        layout.addRow(btn_box)
        self.setLayout(layout)

    def load_data(self):
        row = self.db.fetch_one("SELECT name, description FROM categories WHERE id = ?", (self.cat_id,))
        if row:
            self.name_edit.setText(row["name"])
            self.desc_edit.setPlainText(row["description"] or "")

    def save(self):
        name = self.name_edit.text().strip()
        desc = self.desc_edit.toPlainText().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Название обязательно.")
            return
        if self.cat_id:
            self.db.execute("UPDATE categories SET name=?, description=? WHERE id=?", (name, desc, self.cat_id))
        else:
            try:
                self.db.execute("INSERT INTO categories (name, description) VALUES (?,?)", (name, desc))
            except sqlite3.IntegrityError:
                QMessageBox.warning(self, "Ошибка", "Категория с таким названием уже существует.")
                return
        self.accept()

# ---------- ВКЛАДКА ТОВАРОВ ----------
class ProductTab(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.init_ui()
        self.refresh_products()

    def init_ui(self):
        layout = QVBoxLayout()
        top = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Поиск по названию или артикулу...")
        self.search_edit.textChanged.connect(self.refresh_products)

        self.category_filter = QComboBox()
        self.category_filter.addItem("Все категории", None)
        self.category_filter.currentIndexChanged.connect(self.refresh_products)

        top.addWidget(QLabel("Поиск:"))
        top.addWidget(self.search_edit)
        top.addWidget(QLabel("Категория:"))
        top.addWidget(self.category_filter)
        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Артикул", "Название", "Цена", "Кол-во", "Категория"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_add = QPushButton("Добавить товар")
        btn_edit = QPushButton("Редактировать")
        btn_delete = QPushButton("Удалить")
        btn_add.clicked.connect(self.add_product)
        btn_edit.clicked.connect(self.edit_product)
        btn_delete.clicked.connect(self.delete_product)
        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_edit)
        btn_layout.addWidget(btn_delete)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.setLayout(layout)
        self.load_categories_filter()

    def load_categories_filter(self):
        self.category_filter.clear()
        self.category_filter.addItem("Все категории", None)
        cats = self.db.fetch_all("SELECT id, name FROM categories ORDER BY name")
        for c in cats:
            self.category_filter.addItem(c["name"], c["id"])

    def refresh_products(self):
        search = self.search_edit.text().strip()
        cat_id = self.category_filter.currentData()
        query = """
            SELECT p.id, p.article, p.name, p.price, p.quantity, c.name as cat_name
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.id
            WHERE 1=1
        """
        params = []
        if search:
            query += " AND (p.name LIKE ? OR p.article LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%"])
        if cat_id:
            query += " AND p.category_id = ?"
            params.append(cat_id)
        query += " ORDER BY p.id"

        rows = self.db.fetch_all(query, tuple(params))
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["article"]))
            self.table.setItem(i, 2, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 3, QTableWidgetItem(f"{r['price']:.2f}"))
            self.table.setItem(i, 4, QTableWidgetItem(str(r["quantity"])))
            self.table.setItem(i, 5, QTableWidgetItem(r["cat_name"] or ""))

    def add_product(self):
        dialog = ProductDialog(self.db)
        if dialog.exec_():
            self.load_categories_filter()
            self.refresh_products()

    def edit_product(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите товар.")
            return
        prod_id = int(self.table.item(row, 0).text())
        dialog = ProductDialog(self.db, prod_id)
        if dialog.exec_():
            self.load_categories_filter()
            self.refresh_products()

    def delete_product(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите товар.")
            return
        prod_id = int(self.table.item(row, 0).text())
        active = self.db.fetch_one(
            "SELECT 1 FROM order_items oi JOIN orders o ON oi.order_id = o.id "
            "WHERE oi.product_id = ? AND o.status NOT IN ('DELIVERED','CANCELLED')",
            (prod_id,)
        )
        if active:
            QMessageBox.warning(self, "Ошибка", "Товар используется в активных заказах, удаление запрещено.")
            return
        reply = QMessageBox.question(self, "Подтверждение", "Удалить товар?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db.execute("DELETE FROM products WHERE id = ?", (prod_id,))
            self.refresh_products()

# ---------- ДИАЛОГ ТОВАРА ----------
class ProductDialog(QDialog):
    def __init__(self, db, product_id=None):
        super().__init__()
        self.db = db
        self.product_id = product_id
        self.setWindowTitle("Редактирование товара" if product_id else "Новый товар")
        self.setModal(True)
        self.init_ui()
        if product_id:
            self.load_data()

    def init_ui(self):
        layout = QFormLayout()

        self.article_edit = QLineEdit()
        self.name_edit = QLineEdit()
        self.desc_edit = QTextEdit()
        self.desc_edit.setMaximumHeight(80)
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0, 999999.99)
        self.price_spin.setPrefix("₽ ")
        self.quantity_spin = QSpinBox()
        self.quantity_spin.setRange(0, 999999)

        cat_layout = QHBoxLayout()
        self.category_combo = QComboBox()
        self.load_categories()
        self.btn_new_cat = QPushButton("Новая")
        self.btn_new_cat.clicked.connect(self.add_new_category)
        cat_layout.addWidget(self.category_combo)
        cat_layout.addWidget(self.btn_new_cat)

        layout.addRow("Артикул:", self.article_edit)
        layout.addRow("Название:", self.name_edit)
        layout.addRow("Описание:", self.desc_edit)
        layout.addRow("Цена:", self.price_spin)
        layout.addRow("Количество:", self.quantity_spin)
        layout.addRow("Категория:", cat_layout)

        btn_box = QHBoxLayout()
        btn_ok = QPushButton("Сохранить")
        btn_cancel = QPushButton("Отмена")
        btn_ok.clicked.connect(self.save)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_ok)
        btn_box.addWidget(btn_cancel)
        layout.addRow(btn_box)

        self.setLayout(layout)

    def load_categories(self):
        self.category_combo.clear()
        self.category_combo.addItem("Без категории", None)
        cats = self.db.fetch_all("SELECT id, name FROM categories ORDER BY name")
        for c in cats:
            self.category_combo.addItem(c["name"], c["id"])

    def add_new_category(self):
        dialog = CategoryDialog(self.db)
        if dialog.exec_():
            self.load_categories()
            new_cat = self.db.fetch_one("SELECT MAX(id) as id FROM categories")
            if new_cat:
                idx = self.category_combo.findData(new_cat["id"])
                if idx >= 0:
                    self.category_combo.setCurrentIndex(idx)

    def load_data(self):
        row = self.db.fetch_one("SELECT * FROM products WHERE id = ?", (self.product_id,))
        if row:
            self.article_edit.setText(row["article"])
            self.name_edit.setText(row["name"])
            self.desc_edit.setPlainText(row["description"] or "")
            self.price_spin.setValue(row["price"])
            self.quantity_spin.setValue(row["quantity"])
            cat_id = row["category_id"]
            idx = self.category_combo.findData(cat_id)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

    def save(self):
        article = self.article_edit.text().strip()
        name = self.name_edit.text().strip()
        desc = self.desc_edit.toPlainText().strip()
        price = self.price_spin.value()
        quantity = self.quantity_spin.value()
        cat_id = self.category_combo.currentData()

        if not article or not name:
            QMessageBox.warning(self, "Ошибка", "Артикул и название обязательны.")
            return

        if self.product_id:
            existing = self.db.fetch_one(
                "SELECT id FROM products WHERE article = ? AND id != ?",
                (article, self.product_id)
            )
        else:
            existing = self.db.fetch_one("SELECT id FROM products WHERE article = ?", (article,))

        if existing:
            QMessageBox.warning(self, "Ошибка", "Артикул уже существует.")
            return

        if self.product_id:
            self.db.execute(
                "UPDATE products SET article=?, name=?, description=?, price=?, quantity=?, category_id=? WHERE id=?",
                (article, name, desc, price, quantity, cat_id, self.product_id)
            )
        else:
            self.db.execute(
                "INSERT INTO products (article, name, description, price, quantity, category_id) VALUES (?,?,?,?,?,?)",
                (article, name, desc, price, quantity, cat_id)
            )
        self.accept()

# ---------- ВКЛАДКА ЗАКАЗОВ ----------
class OrderTab(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.init_ui()
        self.refresh_orders()

    def init_ui(self):
        layout = QVBoxLayout()

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Статус:"))
        self.status_filter = QComboBox()
        self.status_filter.addItem("Все", None)
        for st in ["NEW", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED"]:
            self.status_filter.addItem(st, st)
        self.status_filter.currentIndexChanged.connect(self.refresh_orders)

        filter_layout.addWidget(QLabel("Покупатель:"))
        self.customer_filter = QLineEdit()
        self.customer_filter.setPlaceholderText("Часть имени...")
        self.customer_filter.textChanged.connect(self.refresh_orders)

        filter_layout.addWidget(QLabel("Дата с:"))
        self.date_from = QDateEdit()
        self.date_from.setDate(QDate.currentDate().addDays(-30))
        self.date_from.setCalendarPopup(True)
        self.date_from.dateChanged.connect(self.refresh_orders)

        filter_layout.addWidget(QLabel("по:"))
        self.date_to = QDateEdit()
        self.date_to.setDate(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.dateChanged.connect(self.refresh_orders)

        layout.addLayout(filter_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Покупатель", "Телефон", "Дата", "Статус", "Сумма", "Детали"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.doubleClicked.connect(self.view_order_details)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_add = QPushButton("Создать заказ")
        btn_status = QPushButton("Изменить статус")
        btn_details = QPushButton("Просмотр заказа")
        btn_refresh = QPushButton("Обновить")
        btn_add.clicked.connect(self.create_order)
        btn_status.clicked.connect(self.change_status)
        btn_details.clicked.connect(self.view_order_details)
        btn_refresh.clicked.connect(self.refresh_orders)
        btn_layout.addWidget(btn_add)
        btn_layout.addWidget(btn_status)
        btn_layout.addWidget(btn_details)
        btn_layout.addWidget(btn_refresh)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def refresh_orders(self):
        status = self.status_filter.currentData()
        customer = self.customer_filter.text().strip()
        dfrom = self.date_from.date().toString("yyyy-MM-dd")
        dto = self.date_to.date().toString("yyyy-MM-dd")

        query = "SELECT * FROM orders WHERE date(order_date) BETWEEN ? AND ?"
        params = [dfrom, dto]
        if status:
            query += " AND status = ?"
            params.append(status)
        if customer:
            query += " AND customer_name LIKE ?"
            params.append(f"%{customer}%")
        query += " ORDER BY id DESC"

        rows = self.db.fetch_all(query, tuple(params))
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["customer_name"]))
            self.table.setItem(i, 2, QTableWidgetItem(r["customer_phone"] or ""))
            self.table.setItem(i, 3, QTableWidgetItem(r["order_date"]))
            status_item = QTableWidgetItem(r["status"])
            self.set_status_color(status_item, r["status"])
            self.table.setItem(i, 4, status_item)
            self.table.setItem(i, 5, QTableWidgetItem(f"{r['total_amount']:.2f}"))
            self.table.setItem(i, 6, QTableWidgetItem("▶"))

    def set_status_color(self, item, status):
        colors = {
            "NEW": QColor(200, 200, 200),
            "PROCESSING": QColor(255, 255, 0),
            "SHIPPED": QColor(0, 200, 255),
            "DELIVERED": QColor(0, 200, 0),
            "CANCELLED": QColor(255, 100, 100)
        }
        if status in colors:
            item.setBackground(QBrush(colors[status]))

    def create_order(self):
        dialog = OrderDialog(self.db)
        if dialog.exec_():
            self.refresh_orders()

    def change_status(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите заказ.")
            return
        order_id = int(self.table.item(row, 0).text())
        current_status = self.table.item(row, 4).text()
        if current_status in ["DELIVERED", "CANCELLED"]:
            QMessageBox.warning(self, "Ошибка", "Нельзя изменить статус доставленного или отменённого заказа.")
            return
        statuses = ["NEW", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED"]
        items = [s for s in statuses if s != current_status]
        new_status, ok = QInputDialog.getItem(self, "Смена статуса", "Выберите новый статус:", items, 0, False)
        if ok and new_status:
            try:
                self.db.begin()
                if new_status == "CANCELLED":
                    items = self.db.fetch_all("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,))
                    for it in items:
                        self.db.execute(
                            "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                            (it["quantity"], it["product_id"]),
                            commit=False
                        )
                self.db.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id), commit=False)
                self.db.commit()
                self.refresh_orders()
            except Exception as e:
                self.db.rollback()
                QMessageBox.critical(self, "Ошибка", str(e))

    def view_order_details(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите заказ.")
            return
        order_id = int(self.table.item(row, 0).text())
        dialog = OrderDetailsDialog(self.db, order_id)
        dialog.exec_()

# ---------- ДИАЛОГ ДЕТАЛЕЙ ЗАКАЗА ----------
class OrderDetailsDialog(QDialog):
    def __init__(self, db, order_id):
        super().__init__()
        self.db = db
        self.order_id = order_id
        self.setWindowTitle(f"Детали заказа №{order_id}")
        self.setModal(True)
        self.setMinimumSize(500, 300)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        order = self.db.fetch_one("SELECT * FROM orders WHERE id = ?", (self.order_id,))
        if order:
            info = f"Покупатель: {order['customer_name']}  |  Телефон: {order['customer_phone'] or 'не указан'}\n"
            info += f"Дата: {order['order_date']}  |  Статус: {order['status']}  |  Сумма: {order['total_amount']:.2f} ₽"
            self.info_label = QLabel(info)
            layout.addWidget(self.info_label)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID товара", "Название", "Цена", "Кол-во"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

        rows = self.db.fetch_all("""
            SELECT oi.product_id, p.name, oi.price_at_order, oi.quantity
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = ?
        """, (self.order_id,))
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["product_id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.table.setItem(i, 2, QTableWidgetItem(f"{r['price_at_order']:.2f}"))
            self.table.setItem(i, 3, QTableWidgetItem(str(r["quantity"])))

        btn_close = QPushButton("Закрыть")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)
        self.setLayout(layout)

# ---------- ДИАЛОГ СОЗДАНИЯ ЗАКАЗА ----------
class OrderDialog(QDialog):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle("Создание заказа")
        self.setModal(True)
        self.setMinimumWidth(600)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.phone_edit = QLineEdit()
        form.addRow("Имя покупателя:", self.name_edit)
        form.addRow("Телефон:", self.phone_edit)
        layout.addLayout(form)

        group = QGroupBox("Добавить товары в заказ")
        vbox = QVBoxLayout()
        self.product_combo = QComboBox()
        self.refresh_products_combo()
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 9999)
        self.btn_add_item = QPushButton("Добавить позицию")
        self.btn_add_item.clicked.connect(self.add_item)

        hbox = QHBoxLayout()
        hbox.addWidget(QLabel("Товар:"))
        hbox.addWidget(self.product_combo)
        hbox.addWidget(QLabel("Кол-во:"))
        hbox.addWidget(self.qty_spin)
        hbox.addWidget(self.btn_add_item)
        vbox.addLayout(hbox)

        self.items_table = QTableWidget()
        self.items_table.setColumnCount(3)
        self.items_table.setHorizontalHeaderLabels(["Товар", "Цена", "Кол-во"])
        self.items_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        vbox.addWidget(self.items_table)

        group.setLayout(vbox)
        layout.addWidget(group)

        self.total_label = QLabel("Итого: 0.00 ₽")
        layout.addWidget(self.total_label)

        btn_box = QHBoxLayout()
        btn_ok = QPushButton("Оформить заказ")
        btn_cancel = QPushButton("Отмена")
        btn_ok.clicked.connect(self.save_order)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_ok)
        btn_box.addWidget(btn_cancel)
        layout.addLayout(btn_box)

        self.setLayout(layout)

    def refresh_products_combo(self):
        self.product_combo.clear()
        prods = self.db.fetch_all("SELECT id, name, price, quantity FROM products WHERE quantity > 0 ORDER BY name")
        for p in prods:
            self.product_combo.addItem(f"{p['name']} (ост.{p['quantity']})", (p['id'], p['price']))

    def add_item(self):
        idx = self.product_combo.currentIndex()
        if idx < 0:
            return
        prod_id, price = self.product_combo.currentData()
        qty = self.qty_spin.value()
        row = self.items_table.rowCount()
        self.items_table.insertRow(row)
        self.items_table.setItem(row, 0, QTableWidgetItem(self.product_combo.currentText()))
        self.items_table.setItem(row, 1, QTableWidgetItem(f"{price:.2f}"))
        self.items_table.setItem(row, 2, QTableWidgetItem(str(qty)))
        self.items_table.item(row, 0).setData(Qt.UserRole, (prod_id, price, qty))
        self.update_total()

    def update_total(self):
        total = 0.0
        for i in range(self.items_table.rowCount()):
            item = self.items_table.item(i, 0)
            if item:
                prod_id, price, qty = item.data(Qt.UserRole)
                total += price * qty
        self.total_label.setText(f"Итого: {total:.2f} ₽")

    def save_order(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Введите имя покупателя.")
            return
        if self.items_table.rowCount() == 0:
            QMessageBox.warning(self, "Ошибка", "Добавьте хотя бы один товар.")
            return

        phone = self.phone_edit.text().strip()
        items_data = []
        for i in range(self.items_table.rowCount()):
            item = self.items_table.item(i, 0)
            if item:
                prod_id, price, qty = item.data(Qt.UserRole)
                items_data.append((prod_id, qty, price))

        try:
            self.db.begin()
            cursor = self.db.execute(
                "INSERT INTO orders (customer_name, customer_phone, status, total_amount) VALUES (?, ?, 'NEW', 0)",
                (name, phone),
                commit=False
            )
            order_id = cursor.lastrowid
            total = 0.0

            for prod_id, qty, price in items_data:
                prod = self.db.fetch_one("SELECT quantity FROM products WHERE id = ?", (prod_id,))
                if not prod or prod["quantity"] < qty:
                    raise Exception(f"Недостаточно товара (id {prod_id}) на складе.")
                self.db.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, price_at_order) VALUES (?,?,?,?)",
                    (order_id, prod_id, qty, price),
                    commit=False
                )
                self.db.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE id = ?",
                    (qty, prod_id),
                    commit=False
                )
                total += price * qty

            self.db.execute("UPDATE orders SET total_amount = ? WHERE id = ?", (total, order_id), commit=False)
            self.db.commit()
            QMessageBox.information(self, "Успех", f"Заказ №{order_id} создан.")
            self.accept()
        except Exception as e:
            self.db.rollback()
            QMessageBox.critical(self, "Ошибка при создании заказа", str(e))

# ---------- ВКЛАДКА ОТЧЁТОВ ----------
class ReportTab(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        hbox = QHBoxLayout()
        self.report_type = QComboBox()
        self.report_type.addItem("Остатки товаров", "stock")
        self.report_type.addItem("Заказы за период", "orders_period")
        hbox.addWidget(QLabel("Тип отчёта:"))
        hbox.addWidget(self.report_type)

        self.date_from = QDateEdit()
        self.date_from.setDate(QDate.currentDate().addDays(-30))
        self.date_to = QDateEdit()
        self.date_to.setDate(QDate.currentDate())
        self.date_from.setCalendarPopup(True)
        self.date_to.setCalendarPopup(True)
        hbox.addWidget(QLabel("с"))
        hbox.addWidget(self.date_from)
        hbox.addWidget(QLabel("по"))
        hbox.addWidget(self.date_to)

        self.btn_generate = QPushButton("Сформировать")
        self.btn_generate.clicked.connect(self.generate_report)
        hbox.addWidget(self.btn_generate)

        self.btn_export = QPushButton("Экспорт в CSV")
        self.btn_export.clicked.connect(self.export_csv)
        hbox.addWidget(self.btn_export)

        layout.addLayout(hbox)

        self.table = QTableWidget()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

        self.setLayout(layout)

    def generate_report(self):
        rtype = self.report_type.currentData()
        if rtype == "stock":
            rows = self.db.fetch_all("""
                SELECT p.id, p.article, p.name, p.price, p.quantity, c.name as cat
                FROM products p
                LEFT JOIN categories c ON p.category_id = c.id
                ORDER BY p.id
            """)
            self.table.setColumnCount(6)
            self.table.setHorizontalHeaderLabels(["ID", "Артикул", "Название", "Цена", "Кол-во", "Категория"])
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
                self.table.setItem(i, 1, QTableWidgetItem(r["article"]))
                self.table.setItem(i, 2, QTableWidgetItem(r["name"]))
                self.table.setItem(i, 3, QTableWidgetItem(f"{r['price']:.2f}"))
                self.table.setItem(i, 4, QTableWidgetItem(str(r["quantity"])))
                self.table.setItem(i, 5, QTableWidgetItem(r["cat"] or ""))
        elif rtype == "orders_period":
            dfrom = self.date_from.date().toString("yyyy-MM-dd")
            dto = self.date_to.date().toString("yyyy-MM-dd")
            rows = self.db.fetch_all("""
                SELECT id, customer_name, customer_phone, order_date, status, total_amount
                FROM orders
                WHERE date(order_date) BETWEEN ? AND ?
                ORDER BY order_date DESC
            """, (dfrom, dto))
            self.table.setColumnCount(6)
            self.table.setHorizontalHeaderLabels(["ID", "Покупатель", "Телефон", "Дата", "Статус", "Сумма"])
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
                self.table.setItem(i, 1, QTableWidgetItem(r["customer_name"]))
                self.table.setItem(i, 2, QTableWidgetItem(r["customer_phone"] or ""))
                self.table.setItem(i, 3, QTableWidgetItem(r["order_date"]))
                self.table.setItem(i, 4, QTableWidgetItem(r["status"]))
                self.table.setItem(i, 5, QTableWidgetItem(f"{r['total_amount']:.2f}"))

    def export_csv(self):
        if self.table.rowCount() == 0:
            QMessageBox.warning(self, "Ошибка", "Сначала сформируйте отчёт.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить CSV", "", "CSV (*.csv)")
        if not path:
            return
        import csv
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, delimiter=';')
            headers = [self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())]
            writer.writerow(headers)
            for row in range(self.table.rowCount()):
                row_data = []
                for col in range(self.table.columnCount()):
                    item = self.table.item(row, col)
                    row_data.append(item.text() if item else "")
                writer.writerow(row_data)
        QMessageBox.information(self, "Успех", f"Отчёт сохранён в {path}")

# ---------- ЗАПУСК ----------
if __name__ == "__main__":
    app = QApplication(sys.argv)

    app.setStyleSheet("""
        QMainWindow {
            background-color: #f0f0f0;
        }
        QTabWidget::pane {
            border: 1px solid #ccc;
            background: white;
        }
        QTableWidget {
            gridline-color: #d0d0d0;
            alternate-background-color: #f9f9f9;
        }
        QTableWidget::item:selected {
            background-color: #a0c4ff;
        }
        QPushButton {
            background-color: #e0e0e0;
            border: 1px solid #bbb;
            padding: 5px 10px;
            border-radius: 4px;
        }
        QPushButton:hover {
            background-color: #d0d0d0;
        }
        QPushButton:pressed {
            background-color: #c0c0c0;
        }
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
            border: 1px solid #bbb;
            border-radius: 3px;
            padding: 3px;
        }
        QHeaderView::section {
            background-color: #e8e8e8;
            padding: 4px;
            border: 1px solid #ccc;
            font-weight: bold;
        }
    """)

    window = ShopApp()
    window.show()
    sys.exit(app.exec_())