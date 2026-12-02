"""Clever Clues: a desktop port of the iOS word game."""

__version__ = "1.3.6+u1"


def main() -> None:
    from .app import main as run

    run()
