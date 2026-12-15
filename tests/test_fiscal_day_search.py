import unittest
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from fdms_core import FiscalDay
from fdms_guard import App


class Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class Entry:
    def __init__(self):
        self.focused = False

    def focus_set(self):
        self.focused = True


class Button:
    def __init__(self):
        self.options = {}

    def config(self, **options):
        self.options.update(options)


class Timeline:
    def winfo_children(self):
        return []

    def columnconfigure(self, *_args, **_kwargs):
        pass


class FiscalDaySearchTests(unittest.TestCase):
    def make_app(self, query, days, selected=None):
        app = App.__new__(App)
        app.root = object()
        app.fiscal_day_search_var = Value(query)
        app.fiscal_day_search_entry = Entry()
        app.days = days
        app.selected = selected
        app.running = False
        app.btn_scan = Button()
        app._render_cards = lambda: None
        app.log_w = lambda *_args: None
        return app

    def test_find_selects_historical_day_for_existing_scan_button(self):
        day = FiscalDay("100")
        app = self.make_app(" 100 ", [FiscalDay("105"), day])

        App._find_fiscal_day(app)

        self.assertIs(app.selected, day)
        self.assertEqual(app.btn_scan.options["text"], "  SCAN DAY 100  ")
        self.assertEqual(app.btn_scan.options["state"], "normal")

    def test_missing_day_keeps_current_selection(self):
        selected = FiscalDay("105")
        app = self.make_app("100", [selected], selected)

        with patch("fdms_guard.messagebox.showwarning") as showwarning:
            App._find_fiscal_day(app)

        self.assertIs(app.selected, selected)
        self.assertEqual(showwarning.call_args.args[0], "Fiscal day not found")
        self.assertTrue(app.fiscal_day_search_entry.focused)

    def test_selected_historical_day_is_in_visible_cards(self):
        days = [FiscalDay(str(110 - index)) for index in range(10)]
        app = App.__new__(App)
        app.days = days
        app.settings = {"history_days": 10}
        app.selected = days[7]
        app.timeline = Timeline()
        rendered = []
        app._card = lambda _row, _col, day: rendered.append(day)

        App._render_cards(app)

        self.assertEqual(len(rendered), 5)
        self.assertIn(app.selected, rendered)

    def test_empty_query_keeps_current_selection(self):
        selected = FiscalDay("105")
        app = self.make_app(" ", [selected], selected)

        with patch("fdms_guard.messagebox.showwarning") as showwarning:
            App._find_fiscal_day(app)

        self.assertIs(app.selected, selected)
        self.assertEqual(showwarning.call_args.args[0], "Find fiscal day")
        self.assertTrue(app.fiscal_day_search_entry.focused)


if __name__ == "__main__":
    unittest.main()
