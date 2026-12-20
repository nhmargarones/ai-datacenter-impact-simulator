"""Step 2: download the raw data files into data/raw/.

Plain terms: for each source in simulator/config.py, fetch the file once and
save it. If the file is already there, skip it (use --force to re-download).
A small JSON log records when each file was downloaded, because WRI's license
asks us to show "accessed on [date]".

Run:  python scripts/download_data.py [--force]
"""
import json
import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from simulator.config import RAW_DIR, SOURCES

LOG = RAW_DIR / "download_log.json"


def download(url: str, dest: Path) -> None:
    # default requests User-Agent (EIA rejects some custom ones)
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.rename(dest)


def hydroshare_url(resource_id: str, file_name: str) -> str:
    """Ask HydroShare's public API for the download link of one file."""
    page = 1
    while True:
        r = requests.get(f"https://www.hydroshare.org/hsapi/resource/{resource_id}/files/",
                         params={"page": page}, timeout=60)
        r.raise_for_status()
        d = r.json()
        for f in d["results"]:
            if f["file_name"] == file_name:
                return f["url"].replace("http://", "https://", 1)
        if not d.get("next"):
            raise FileNotFoundError(file_name)
        page += 1


def main(force: bool = False) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    for key, src in SOURCES.items():
        dest = RAW_DIR / src["file"]
        if dest.exists() and not force:
            print(f"[skip] {dest.name} already downloaded")
            continue
        url = src.get("url") or hydroshare_url(src["hydroshare_id"], src["hydroshare_name"])
        print(f"[get ] {url}")
        download(url, dest)
        log[key] = {"url": url, "accessed": date.today().isoformat()}
        print(f"       saved {dest.stat().st_size/1e6:.1f} MB")
    LOG.write_text(json.dumps(log, indent=2))


if __name__ == "__main__":
    main(force="--force" in sys.argv)
