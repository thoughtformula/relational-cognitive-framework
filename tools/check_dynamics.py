"""Compatibility entry point for the bounded RCF 0.3 fixture checks.

The implementation lives in reference.rcf.dynamics to avoid duplicate validators.
Run: python tools/check_dynamics.py examples/dynamics.json
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reference.rcf.dynamics import validate, main  # noqa: E402


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'examples/dynamics.json')
