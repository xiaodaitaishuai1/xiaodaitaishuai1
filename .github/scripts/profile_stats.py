import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def public_commits(author):
    query = urlencode({"q": f"author:{author} is:public", "per_page": 1})
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    request = Request("https://api.github.com/search/commits?" + query, headers=headers)
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result["incomplete_results"]:
        raise ValueError(f"Incomplete commit search for {author}")
    return result["total_count"]


def update_card(path, total):
    card = ET.parse(path)
    commits = card.find(".//*[@data-testid='commits']")
    description = card.find(".//*[@id='descId']")
    if commits is None or description is None:
        raise ValueError("The statistics service did not return a complete card")
    commits.text = f"{total:,}"
    description.text = re.sub(r"Total Commits\s*:\s*[\d,.kKmM]+",
                              f"Total public commits across both accounts: {total}", description.text)
    card.write(path, encoding="utf-8")


if __name__ == "__main__":
    counts = {name: public_commits(name) for name in ("xiaodaitaishuai1", "sjianji")}
    total = sum(counts.values())
    print(f"Public commit counts: {counts}, total: {total}", flush=True)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    for path in (Path("dist/stats.svg"), Path("dist/stats-dark.svg")):
        update_card(path, total)
