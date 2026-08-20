import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import datetime
import json
import csv
from collections import defaultdict
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


class Database:
    def __init__(self, db_file="finance.db"):
        self.conn = sqlite3.connect(db_file)
        self.cursor = self.conn.cursor()
        self.setup_tables()
        self.seed_defaults()

    def setup_tables(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                type TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS budgets (
                category TEXT PRIMARY KEY,
                limit_amount REAL NOT NULL,
                month TEXT NOT NULL
            )
        ''')
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS categories (
                name TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                color TEXT DEFAULT '#666666'
            )
        ''')
        self.conn.commit()

    def seed_defaults(self):
        defaults = [
            ("Salary", "income", "#2ecc71"),
            ("Freelance", "income", "#27ae60"),
            ("Investments", "income", "#1abc9c"),
            ("Food", "expense", "#e74c3c"),
            ("Transport", "expense", "#e67e22"),
            ("Shopping", "expense", "#f39c12"),
            ("Entertainment", "expense", "#9b59b6"),
            ("Bills", "expense", "#3498db"),
            ("Health", "expense", "#e91e63"),
            ("Education", "expense", "#00bcd4"),
            ("Other", "expense", "#95a5a6"),
        ]
        for name, type_, color in defaults:
            self.cursor.execute(
                "INSERT OR IGNORE INTO categories (name, type, color) VALUES (?, ?, ?)",
                (name, type_, color)
            )
        self.conn.commit()

    def add_transaction(self, date, type_, category, amount, description=""):
        self.cursor.execute('''
            INSERT INTO transactions (date, type, category, amount, description)
            VALUES (?, ?, ?, ?, ?)
        ''', (date, type_, category, amount, description))
        self.conn.commit()
        return self.cursor.lastrowid

    def delete_transaction(self, trans_id):
        self.cursor.execute("DELETE FROM transactions WHERE id = ?", (trans_id,))
        self.conn.commit()

    def get_transactions(self, month=None, category=None, type_=None, search=""):
        query = "SELECT * FROM transactions WHERE 1=1"
        params = []
        if month:
            query += " AND strftime('%Y-%m', date) = ?"
            params.append(month)
        if category:
            query += " AND category = ?"
            params.append(category)
        if type_:
            query += " AND type = ?"
            params.append(type_)
        if search:
            query += " AND (description LIKE ? OR category LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%"])
        query += " ORDER BY date DESC, created_at DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_summary(self, month=None):
        query = "SELECT type, SUM(amount) FROM transactions"
        params = []
        if month:
            query += " WHERE strftime('%Y-%m', date) = ?"
            params.append(month)
        query += " GROUP BY type"
        self.cursor.execute(query, params)
        result = {row[0]: row[1] or 0 for row in self.cursor.fetchall()}
        return {
            'income': result.get('income', 0),
            'expense': result.get('expense', 0),
            'balance': result.get('income', 0) - result.get('expense', 0)
        }

    def get_category_breakdown(self, month=None, type_="expense"):
        query = "SELECT category, SUM(amount) FROM transactions WHERE type = ?"
        params = [type_]
        if month:
            query += " AND strftime('%Y-%m', date) = ?"
            params.append(month)
        query += " GROUP BY category ORDER BY SUM(amount) DESC"
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def get_monthly_trend(self, months=6):
        query = '''
            SELECT strftime('%Y-%m', date) as month, type, SUM(amount)
            FROM transactions
            WHERE date >= date('now', '-{} months')
            GROUP BY month, type
            ORDER BY month
        '''.format(months)
        self.cursor.execute(query)
        data = defaultdict(lambda: {'income': 0, 'expense': 0})
        for row in self.cursor.fetchall():
            data[row[0]][row[1]] = row[2]
        return dict(data)

    def set_budget(self, category, limit_amount, month):
        self.cursor.execute('''
            INSERT OR REPLACE INTO budgets (category, limit_amount, month)
            VALUES (?, ?, ?)
        ''', (category, limit_amount, month))
        self.conn.commit()

    def get_budgets(self, month):
        self.cursor.execute('''
            SELECT b.category, b.limit_amount, COALESCE(SUM(t.amount), 0)
            FROM budgets b
            LEFT JOIN transactions t ON b.category = t.category 
                AND t.type = 'expense' 
                AND strftime('%Y-%m', t.date) = b.month
            WHERE b.month = ?
            GROUP BY b.category
        ''', (month,))
        return self.cursor.fetchall()

    def get_categories(self, type_=None):
        if type_:
            self.cursor.execute("SELECT name, color FROM categories WHERE type = ?", (type_,))
        else:
            self.cursor.execute("SELECT name, color FROM categories")
        return self.cursor.fetchall()

    def add_category(self, name, type_, color="#666666"):
        self.cursor.execute("INSERT OR IGNORE INTO categories (name, type, color) VALUES (?, ?, ?)",
                          (name, type_, color))
        self.conn.commit()

    def export_csv(self, filename, month=None):
        transactions = self.get_transactions(month=month)
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['ID', 'Date', 'Type', 'Category', 'Amount', 'Description'])
            writer.writerows(transactions)


class FinanceApp:
    def __init__(self, root):
        self.root = root
        self.root.title("💰 Personal Finance Manager")
        self.root.geometry("1200x800")
        self.root.configure(bg="#f5f6fa")
        
        self.db = Database()
        self.current_month = datetime.datetime.now().strftime("%Y-%m")
        
        self.setup_styles()
        self.build_ui()
        self.refresh_all()

    def setup_styles(self):
        self.colors = {
            'bg': "#f5f6fa",
            'card': "#ffffff",
            'primary': "#4834d4",
            'success': "#2ecc71",
            'danger': "#e74c3c",
            'warning': "#f39c12",
            'text': "#2c3e50",
            'muted': "#7f8c8d"
        }
        
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Card.TFrame", background=self.colors['card'])
        style.configure("Title.TLabel", font=("Helvetica", 24, "bold"), background=self.colors['bg'], foreground=self.colors['text'])
        style.configure("CardTitle.TLabel", font=("Helvetica", 14, "bold"), background=self.colors['card'], foreground=self.colors['text'])
        style.configure("Amount.TLabel", font=("Helvetica", 20, "bold"), background=self.colors['card'])
        style.configure("Muted.TLabel", font=("Helvetica", 10), background=self.colors['card'], foreground=self.colors['muted'])

    def build_ui(self):
        # Header
        header = tk.Frame(self.root, bg=self.colors['primary'], height=70)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        
        tk.Label(header, text="💰 Personal Finance Manager", 
                font=("Helvetica", 20, "bold"), bg=self.colors['primary'], 
                fg="white").pack(side=tk.LEFT, padx=20, pady=15)
        
        self.month_var = tk.StringVar(value=self.current_month)
        month_combo = ttk.Combobox(header, textvariable=self.month_var, 
                                   values=self.get_month_options(), width=12, state="readonly")
        month_combo.pack(side=tk.RIGHT, padx=20, pady=20)
        month_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_all())
        
        tk.Label(header, text="Month:", bg=self.colors['primary'], 
                fg="white", font=("Helvetica", 11)).pack(side=tk.RIGHT)

        # Main Container
        main = tk.Frame(self.root, bg=self.colors['bg'])
        main.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        # Summary Cards
        cards_frame = tk.Frame(main, bg=self.colors['bg'])
        cards_frame.pack(fill=tk.X, pady=(0, 20))
        
        self.balance_card = self.create_card(cards_frame, "Current Balance", "$0.00", self.colors['primary'])
        self.income_card = self.create_card(cards_frame, "Total Income", "$0.00", self.colors['success'])
        self.expense_card = self.create_card(cards_frame, "Total Expenses", "$0.00", self.colors['danger'])
        
        self.balance_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        self.income_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        self.expense_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        # Content Split
        content = tk.Frame(main, bg=self.colors['bg'])
        content.pack(fill=tk.BOTH, expand=True)

        # Left Panel - Transactions & Budgets
        left = tk.Frame(content, bg=self.colors['bg'])
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Add Transaction Section
        add_frame = tk.LabelFrame(left, text=" Add Transaction ", 
                                  font=("Helvetica", 12, "bold"), bg=self.colors['card'],
                                  fg=self.colors['text'], padx=15, pady=15)
        add_frame.pack(fill=tk.X, pady=(0, 15))
        
        # Form grid
        tk.Label(add_frame, text="Type:", bg=self.colors['card'], fg=self.colors['text']).grid(row=0, column=0, sticky=tk.W, pady=5)
        self.type_var = tk.StringVar(value="expense")
        type_combo = ttk.Combobox(add_frame, textvariable=self.type_var, 
                                  values=["income", "expense"], width=12, state="readonly")
        type_combo.grid(row=0, column=1, sticky=tk.W, padx=5, pady=5)
        type_combo.bind("<<ComboboxSelected>>", lambda e: self.update_categories())

        tk.Label(add_frame, text="Category:", bg=self.colors['card'], fg=self.colors['text']).grid(row=0, column=2, sticky=tk.W, padx=(15,0), pady=5)
        self.cat_var = tk.StringVar()
        self.cat_combo = ttk.Combobox(add_frame, textvariable=self.cat_var, width=15, state="readonly")
        self.cat_combo.grid(row=0, column=3, sticky=tk.W, padx=5, pady=5)

        tk.Label(add_frame, text="Amount:", bg=self.colors['card'], fg=self.colors['text']).grid(row=1, column=0, sticky=tk.W, pady=5)
        self.amount_var = tk.StringVar()
        tk.Entry(add_frame, textvariable=self.amount_var, width=15).grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        tk.Label(add_frame, text="Date:", bg=self.colors['card'], fg=self.colors['text']).grid(row=1, column=2, sticky=tk.W, padx=(15,0), pady=5)
        self.date_var = tk.StringVar(value=datetime.datetime.now().strftime("%Y-%m-%d"))
        tk.Entry(add_frame, textvariable=self.date_var, width=15).grid(row=1, column=3, sticky=tk.W, padx=5, pady=5)

        tk.Label(add_frame, text="Note:", bg=self.colors['card'], fg=self.colors['text']).grid(row=2, column=0, sticky=tk.W, pady=5)
        self.desc_var = tk.StringVar()
        tk.Entry(add_frame, textvariable=self.desc_var, width=40).grid(row=2, column=1, columnspan=3, sticky=tk.W, padx=5, pady=5)

        btn_frame = tk.Frame(add_frame, bg=self.colors['card'])
        btn_frame.grid(row=3, column=0, columnspan=4, pady=10)
        
        tk.Button(btn_frame, text="➕ Add Transaction", command=self.add_transaction,
                 bg=self.colors['primary'], fg="white", font=("Helvetica", 10, "bold"),
                 padx=20, pady=5, cursor="hand2", relief=tk.FLAT).pack(side=tk.LEFT, padx=5)
        
        tk.Button(btn_frame, text="📊 Set Budget", command=self.open_budget_dialog,
                 bg=self.colors['warning'], fg="white", font=("Helvetica", 10, "bold"),
                 padx=20, pady=5, cursor="hand2", relief=tk.FLAT).pack(side=tk.LEFT, padx=5)

        # Transactions List
        list_frame = tk.LabelFrame(left, text=" Recent Transactions ", 
                                   font=("Helvetica", 12, "bold"), bg=self.colors['card'],
                                   fg=self.colors['text'], padx=10, pady=10)
        list_frame.pack(fill=tk.BOTH, expand=True)

        # Filter bar
        filter_frame = tk.Frame(list_frame, bg=self.colors['card'])
        filter_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.search_var = tk.StringVar()
        self.search_var.trace('w', lambda *args: self.load_transactions())
        tk.Entry(filter_frame, textvariable=self.search_var, width=30).pack(side=tk.LEFT, padx=5)
        tk.Label(filter_frame, text="🔍", bg=self.colors['card']).pack(side=tk.LEFT)
        
        tk.Button(filter_frame, text="📥 Export CSV", command=self.export_csv,
                 bg=self.colors['muted'], fg="white", cursor="hand2", relief=tk.FLAT).pack(side=tk.RIGHT, padx=5)
        tk.Button(filter_frame, text="🗑️ Delete Selected", command=self.delete_transaction,
                 bg=self.colors['danger'], fg="white", cursor="hand2", relief=tk.FLAT).pack(side=tk.RIGHT, padx=5)

        # Treeview
        cols = ("ID", "Date", "Type", "Category", "Amount", "Description")
        self.tree = ttk.Treeview(list_frame, columns=cols, show="headings", height=12)
        for col in cols:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100 if col != "Description" else 200)
        self.tree.column("ID", width=0, stretch=False)
        self.tree.pack(fill=tk.BOTH, expand=True)

        # Right Panel - Charts & Budgets
        right = tk.Frame(content, bg=self.colors['bg'], width=400)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, padx=(20, 0))
        right.pack_propagate(False)

        # Budget Progress
        budget_frame = tk.LabelFrame(right, text=" Budget Status ", 
                                     font=("Helvetica", 12, "bold"), bg=self.colors['card'],
                                     fg=self.colors['text'], padx=10, pady=10)
        budget_frame.pack(fill=tk.X, pady=(0, 15))
        
        self.budget_canvas = tk.Canvas(budget_frame, bg=self.colors['card'], 
                                       highlightthickness=0, height=150)
        self.budget_canvas.pack(fill=tk.X)

        # Charts
        chart_frame = tk.LabelFrame(right, text=" Spending Breakdown ", 
                                    font=("Helvetica", 12, "bold"), bg=self.colors['card'],
                                    fg=self.colors['text'])
        chart_frame.pack(fill=tk.BOTH, expand=True)

        self.fig, self.ax = plt.subplots(figsize=(4, 4), facecolor=self.colors['card'])
        self.canvas = FigureCanvasTkAgg(self.fig, chart_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.update_categories()

    def create_card(self, parent, title, value, color):
        card = tk.Frame(parent, bg=self.colors['card'], padx=20, pady=15, 
                       highlightbackground="#ddd", highlightthickness=1)
        tk.Label(card, text=title, font=("Helvetica", 12), bg=self.colors['card'], 
                fg=self.colors['muted']).pack(anchor=tk.W)
        lbl = tk.Label(card, text=value, font=("Helvetica", 24, "bold"), 
                      bg=self.colors['card'], fg=color)
        lbl.pack(anchor=tk.W, pady=(5, 0))
        return card

    def get_month_options(self):
        months = []
        for i in range(12):
            d = datetime.datetime.now() - datetime.timedelta(days=30*i)
            months.append(d.strftime("%Y-%m"))
        return months

    def update_categories(self):
        type_ = self.type_var.get()
        cats = self.db.get_categories(type_)
        self.cat_combo['values'] = [c[0] for c in cats]
        if cats:
            self.cat_var.set(cats[0][0])

    def add_transaction(self):
        try:
            amount = float(self.amount_var.get())
            if amount <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Please enter a valid amount")
            return

        self.db.add_transaction(
            self.date_var.get(),
            self.type_var.get(),
            self.cat_var.get(),
            amount,
            self.desc_var.get()
        )
        self.amount_var.set("")
        self.desc_var.set("")
        self.refresh_all()
        messagebox.showinfo("Success", "Transaction added!")

    def delete_transaction(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Warning", "Please select a transaction to delete")
            return
        if messagebox.askyesno("Confirm", "Delete this transaction?"):
            item = self.tree.item(selected[0])
            self.db.delete_transaction(item['values'][0])
            self.refresh_all()

    def load_transactions(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        month = self.month_var.get()
        search = self.search_var.get()
        for row in self.db.get_transactions(month=month, search=search):
            tags = ()
            if row[2] == 'income':
                tags = ('income',)
            else:
                tags = ('expense',)
            self.tree.insert("", tk.END, values=row, tags=tags)
        
        self.tree.tag_configure('income', foreground=self.colors['success'])
        self.tree.tag_configure('expense', foreground=self.colors['danger'])

    def refresh_summary(self):
        summary = self.db.get_summary(self.month_var.get())
        self.balance_card.winfo_children()[1].config(
            text=f"${summary['balance']:,.2f}",
            fg=self.colors['success'] if summary['balance'] >= 0 else self.colors['danger']
        )
        self.income_card.winfo_children()[1].config(text=f"${summary['income']:,.2f}")
        self.expense_card.winfo_children()[1].config(text=f"${summary['expense']:,.2f}")

    def refresh_budgets(self):
        self.budget_canvas.delete("all")
        budgets = self.db.get_budgets(self.month_var.get())
        
        if not budgets:
            self.budget_canvas.create_text(200, 75, text="No budgets set for this month",
                                          fill=self.colors['muted'], font=("Helvetica", 11))
            return

        y = 10
        for cat, limit, spent in budgets:
            pct = min((spent / limit * 100) if limit > 0 else 0, 100)
            color = self.colors['success'] if pct < 80 else self.colors['warning'] if pct < 100 else self.colors['danger']
            
            self.budget_canvas.create_text(5, y, text=cat[:15], anchor=tk.W, 
                                          fill=self.colors['text'], font=("Helvetica", 9, "bold"))
            self.budget_canvas.create_text(390, y, text=f"${spent:,.0f} / ${limit:,.0f}", 
                                          anchor=tk.E, fill=self.colors['muted'], font=("Helvetica", 9))
            y += 18
            
            # Background bar
            self.budget_canvas.create_rectangle(5, y, 390, y+12, fill="#ecf0f1", outline="")
            # Progress bar
            self.budget_canvas.create_rectangle(5, y, 5 + (385 * pct/100), y+12, fill=color, outline="")
            y += 22

        self.budget_canvas.config(height=max(150, y))

    def refresh_chart(self):
        self.ax.clear()
        data = self.db.get_category_breakdown(self.month_var.get(), "expense")
        
        if not data:
            self.ax.text(0.5, 0.5, "No expense data", ha='center', va='center', 
                        transform=self.ax.transAxes, fontsize=12, color=self.colors['muted'])
        else:
            labels, values = zip(*data)
            colors = [self.db.get_categories()[i][1] if i < len(self.db.get_categories()) else "#666" 
                     for i in range(len(labels))]
            self.ax.pie(values, labels=labels, autopct='%1.1f%%', startangle=90, 
                       colors=colors, textprops={'fontsize': 9})
            self.ax.axis('equal')
        
        self.fig.tight_layout()
        self.canvas.draw()

    def refresh_all(self):
        self.load_transactions()
        self.refresh_summary()
        self.refresh_budgets()
        self.refresh_chart()

    def open_budget_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Set Monthly Budget")
        dialog.geometry("350x200")
        dialog.configure(bg=self.colors['card'])
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(dialog, text="Category:", bg=self.colors['card']).pack(pady=(15, 5))
        cat_var = tk.StringVar()
        cat_combo = ttk.Combobox(dialog, textvariable=cat_var, 
                                values=[c[0] for c in self.db.get_categories("expense")], 
                                state="readonly", width=20)
        cat_combo.pack()
        if cat_combo['values']:
            cat_var.set(cat_combo['values'][0])

        tk.Label(dialog, text="Monthly Limit ($):", bg=self.colors['card']).pack(pady=(10, 5))
        limit_var = tk.StringVar()
        tk.Entry(dialog, textvariable=limit_var, width=20).pack()

        def save():
            try:
                limit = float(limit_var.get())
                self.db.set_budget(cat_var.get(), limit, self.month_var.get())
                self.refresh_budgets()
                dialog.destroy()
                messagebox.showinfo("Success", "Budget saved!")
            except ValueError:
                messagebox.showerror("Error", "Please enter a valid amount")

        tk.Button(dialog, text="Save Budget", command=save,
                 bg=self.colors['primary'], fg="white", padx=20, pady=5).pack(pady=20)

    def export_csv(self):
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"transactions_{self.month_var.get()}.csv"
        )
        if filename:
            self.db.export_csv(filename, self.month_var.get())
            messagebox.showinfo("Success", f"Exported to {filename}")


if __name__ == "__main__":
    root = tk.Tk()
    app = FinanceApp(root)
    root.mainloop()