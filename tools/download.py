"""Downloads the 7 CSV files of the DEBS 2022 data set (about 30 GB) from Zenodo.
"""
import sys
import urllib.request
from pathlib import Path

folder = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
folder.mkdir(parents=True, exist_ok=True)

for day in ["08", "09", "10", "11", "12", "13", "14"]:
    name = f"debs2022-gc-trading-day-{day}-11-21.csv"
    target = folder / name
    if target.exists():
        print("already have", name)
        continue
    url = f"https://zenodo.org/records/6382482/files/{name}?download=1"
    print("downloading", name, "(a few GB, this takes a while)")
    temporary = folder / (name + ".part")
    urllib.request.urlretrieve(url, temporary)
    temporary.rename(target)
print("done")
