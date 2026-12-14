"""Package entry point for the Personal Organizer application."""

from pathlib import Path
import sys


def main() -> None:
    """Load the repository-level CLI without requiring an editable install."""
    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from main import main as run_cli

    run_cli()
