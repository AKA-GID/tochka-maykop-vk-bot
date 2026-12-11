"""Compatibility entry point for the pilot release installer."""
from pathlib import Path


def load_tests(loader, tests, pattern):
    # Discovery already visits the tests package. A named run needs it explicitly.
    if pattern is None:
        root = Path(__file__).resolve().parent
        return loader.discover(str(root / "tests"), top_level_dir=str(root))
    return tests
