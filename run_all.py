"""One script to run every step. Works on Windows, macOS and Linux.

    python run_all.py setup        install the Python packages
    python run_all.py download     download the data set into data/raw (~30 GB)
    python run_all.py all          test, analyze, bench, verify, dashboard, report
    python run_all.py demo         the same on small fake data (no download needed)

Single steps: test, analyze, bench, verify, dashboard, report.
Use --data FOLDER to point at another data folder (default: data/raw).
"""
import argparse
import importlib.util
import shutil
import subprocess
import sys

PYTHON = sys.executable
VERIFY_DAYS = 2   # the slow reference implementation checks the first 2 days


def run(*command, folder=None):
    print(">", " ".join(command), flush=True)
    subprocess.run(command, check=True, cwd=folder)


def step_setup(data):
    run(PYTHON, "-m", "pip", "install", "-r", "requirements.txt")


def step_download(data):
    run(PYTHON, "tools/download.py", data)


def step_test(data):
    run(PYTHON, "-m", "pytest", "-q")


def step_analyze(data):
    run(PYTHON, "tools/analyze.py", "--data", data, "--out", "results/dataset")


def step_bench(data):
    run(PYTHON, "tools/bench.py", "--data", data, "--out", "results/bench")


def step_verify(data):
    days = str(VERIFY_DAYS)
    run(PYTHON, "-m", "trend.run", "--data", data, "--max-files", days, "--out", "results/verify/engine")
    run(PYTHON, "tools/reference.py", "--data", data, "--max-files", days, "--out", "results/verify/reference")
    run(PYTHON, "tools/verify.py", "results/verify/engine", "results/verify/reference",
        "--out", "results/verify.json", "--scope", f"the first {days} days of the data (all exchanges)")


def step_dashboard(data):
    run(PYTHON, "tools/dashboard.py", "--run", "results/bench/runs/main", "--out", "results/dashboard.html")
    if importlib.util.find_spec("playwright"):
        run(PYTHON, "tools/screenshot.py", "results/dashboard.html", "report/figures/dashboard.png")
    else:
        print("Tip: open results/dashboard.html, take a screenshot and save it as "
              "report/figures/dashboard.png for the report.")


def step_report(data):
    run(PYTHON, "tools/report_assets.py")
    if shutil.which("latexmk"):
        run("latexmk", "-pdf", "-interaction=nonstopmode", "main.tex", folder="report")
    else:
        print("No LaTeX found. Upload the report/ folder to Overleaf and compile main.tex there.")


def step_demo(data):
    run(PYTHON, "tools/gen_synthetic.py", "--out", "data/synthetic", "--days", "3", "--events", "2000000")
    step_all("data/synthetic")


def step_all(data):
    for step in (step_test, step_analyze, step_bench, step_verify, step_dashboard, step_report):
        step(data)


if __name__ == "__main__":
    steps = {name[5:]: function for name, function in globals().items() if name.startswith("step_")}
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("step", choices=list(steps))
    parser.add_argument("--data", default="data/raw")
    args = parser.parse_args()
    steps[args.step](args.data)
