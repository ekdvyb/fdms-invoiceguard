"""Install this project's third-party dependencies from requirements.txt.

The application also uses Python standard-library modules, which do not need
installation. Tkinter is included with most Python distributions; on Linux it
may need to be installed separately through the system package manager.
"""

from pathlib import Path
import subprocess
import sys


STANDARD_LIBRARY_MODULES = (
    "argparse",
    "ast",
    "concurrent.futures",
    "datetime",
    "dataclasses",
    "json",
    "os",
    "pathlib",
    "queue",
    "re",
    "subprocess",
    "sys",
    "tempfile",
    "threading",
    "time",
    "tkinter",
    "typing",
    "unittest",
    "webbrowser",
)

THIRD_PARTY_MODULES = ("requests", "pyodbc", "xlsxwriter", "openpyxl", "pandas")


def main() -> None:
    requirements_file = Path(__file__).with_name("requirements.txt")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(requirements_file)],
        check=True,
    )


if __name__ == "__main__":
    main()
