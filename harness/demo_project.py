"""Synthetic demo projects (original, deliberately incomplete) for PCE v0.2.
1) inventory: one bug (qty ignored). 2) expenses: two dependent tasks (qty stored, then total)."""
import os

FILES = {
    "README.md": "# Demo Inventory (synthetic)\n\nA tiny original inventory library used to demonstrate the restricted Project Completion Engine offline.\n",
    "AGENTS.md": "Never modify the original project; work only in the staging copy. Evidence required before completion.\n",
    "REQUIREMENTS.md": "# Requirements\n\n- add_item stores the quantity passed by the caller\n- total_value sums price * quantity for all items\n",
    "inventory.py": (
        'ITEMS = []\n\n\n'
        'def add_item(name, price, qty=1):\n'
        '    ITEMS.append({"name": name, "price": price, "qty": 1})   # BUG: ignores qty\n\n\n'
        'def total_value():\n'
        '    return sum(i["price"] * i.get("qty", 0) for i in ITEMS)\n'
    ),
    "tests/test_inventory.py": (
        "import unittest\nimport inventory\n\n\n"
        "class TestInventory(unittest.TestCase):\n"
        "    def setUp(self):\n        inventory.ITEMS.clear()\n\n"
        "    def test_add_quantity(self):\n        inventory.add_item('a', 2, 3)\n        self.assertEqual(inventory.ITEMS[0]['qty'], 3)\n\n"
        "    def test_total_value(self):\n        inventory.add_item('a', 2, 3)\n        self.assertEqual(inventory.total_value(), 6)\n"
    ),
}

FIXES = {
    "fix-load": {
        "depends_on": [],
        "changes": [{
            "file": "inventory.py",
            "find": 'ITEMS.append({"name": name, "price": price, "qty": 1})   # BUG: ignores qty',
            "replace": 'ITEMS.append({"name": name, "price": price, "qty": qty})',
        }],
    }
}

# --- second synthetic project (different module names, two dependent tasks) -------------------
EXPENSE_FILES = {
    "README.md": "# Demo Expenses (synthetic)\n\nTiny expense tracker with two deliberately incomplete functions.\n",
    "REQUIREMENTS.md": "# Requirements\n\n- add_expense records quantity with each entry\n- total_expenses sums amount * quantity\n",
    "expense.py": (
        'EXPENSES = []\n\n\n'
        'def add_expense(label, amount, qty=1):\n'
        '    EXPENSES.append({"label": label, "amount": amount, "qty": 1})   # BUG: ignores qty\n\n\n'
        'def total_expenses():\n'
        '    return 0   # BUG: not implemented\n'
    ),
    "tests/test_expense.py": (
        "import unittest\nimport expense\n\n\n"
        "class TestExpense(unittest.TestCase):\n"
        "    def setUp(self):\n        expense.EXPENSES.clear()\n\n"
        "    def test_qty_recorded(self):\n        expense.add_expense('x', 5, 4)\n        self.assertEqual(expense.EXPENSES[0]['qty'], 4)\n\n"
        "    def test_total(self):\n        expense.add_expense('x', 5, 4)\n        self.assertEqual(expense.total_expenses(), 20)\n"
    ),
}

FIXES_EXPENSES = {
    "exp-1": {
        "depends_on": [],
        "changes": [{
            "file": "expense.py",
            "find": 'EXPENSES.append({"label": label, "amount": amount, "qty": 1})   # BUG: ignores qty',
            "replace": 'EXPENSES.append({"label": label, "amount": amount, "qty": qty})',
        }],
    },
    "exp-2": {
        "depends_on": ["exp-1"],
        "changes": [{
            "file": "expense.py",
            "find": '    return 0   # BUG: not implemented',
            "replace": '    return sum(e["amount"] * e.get("qty", 0) for e in EXPENSES)',
        }],
    },
}

def _write(dst, files):
    for rel, text in files.items():
        p = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    return dst

def make_demo_project(dst):
    return _write(dst, FILES)

def make_expenses_project(dst):
    return _write(dst, EXPENSE_FILES)
