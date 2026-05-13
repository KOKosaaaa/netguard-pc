"""PyInstaller launcher: bootstraps the netguard package.

PyInstaller does not put the entry-point script inside the package's
namespace, so `from .ui.app_controller import ...` style relative imports
in app.py would fail when run as __main__. This shim imports the package
properly so relative imports inside `netguard.app` keep working.
"""
from netguard.app import main

if __name__ == "__main__":
    raise SystemExit(main())
