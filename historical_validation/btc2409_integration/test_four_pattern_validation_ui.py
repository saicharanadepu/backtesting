from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock
import ast
import hashlib
import json

from four_pattern_validation_ui import runner_args, read_results, ROOT, ENGINE
from research_menu import FOUR_PATTERN_VALIDATION, CATALOG, SECTIONS, select


def test_new_menu_and_unchanged_default():
    st = MagicMock()
    st.radio.return_value = FOUR_PATTERN_VALIDATION
    assert select(st) == FOUR_PATTERN_VALIDATION
    assert st.radio.call_args.kwargs["index"] == SECTIONS.index(CATALOG)
    assert SECTIONS[-1] == FOUR_PATTERN_VALIDATION


def test_route():
    source = (ROOT / "crypto_strategy_backtesting_parallel.py").read_text()
    tree = ast.parse(source)
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    route = next(n for n in main.body if isinstance(n, ast.If) and ast.unparse(n.test) == "mode_phase == FOUR_PATTERN_VALIDATION")
    assert isinstance(route.body[-1], ast.Return)
    assert "render(st, choose_folder)" in ast.unparse(route)


def test_runner():
    with TemporaryDirectory() as tmp:
        source = Path(tmp)
        output = source / "fresh"
        args = runner_args(source, date(2023, 1, 1), date(2023, 12, 31), output)
        assert args[args.index("--mode") + 1] == "shortlist"
        assert args[args.index("--start") + 1] == "2023-01-01"
        assert args[args.index("--end") + 1] == "2023-12-31"
        assert args[args.index("--out") + 1] == str(output)
        assert args[args.index("--candles") + 1] == str(source)
        assert Path(args[2]) == ENGINE
        try:
            runner_args(source, date(2023, 12, 31), date(2023, 1, 1), output)
        except ValueError:
            pass
        else:
            raise AssertionError("Reversed dates accepted")


def test_saved_reference():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        data = ROOT / "historical_validation_engine/reference/verified_shortlist_development.csv"
        (path / "four_candidates.csv").write_bytes(data.read_bytes())
        frame = read_results(path)
        assert frame.trades.tolist() == [68,43,77,33]
        manifest = json.loads((ENGINE.parent/"candidates.json").read_text())
        assert len(manifest["candidates"]) == 4

if __name__ == "__main__":
    test_new_menu_and_unchanged_default()
    test_route()
    test_runner()
    test_saved_reference()
    print("Four-pattern menu, route, command arguments, date validation and saved results: PASS")
