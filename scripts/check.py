"""Run the same offline checks locally and in CI."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    for args in (["-m", "compileall", "-q", "vk_worker.py", "maykop_vk", "tests"],
                 ["-m", "unittest", "-v", "test_vk_worker"]):
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
