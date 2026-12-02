import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


SVG = "http://www.w3.org/2000/svg"
CARD_WIDTH = 620
CARD_HEIGHT = 228
THEMES = {
    "": dict(bg="#FFFFFF", border="#D1D9E0", title="#6D28D9", text="#24292F", muted="#57606A", green="#1A7F37"),
    "-dark": dict(bg="#0D1117", border="#30363D", title="#C084FC", text="#E6EDF3", muted="#9198A1", green="#3FB950"),
}
ONE_DAY = timedelta(days=1)
RECENT_DAYS = 31


def api_json(endpoint, **params):
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    query = "?" + urlencode(params) if params else ""
    request = Request(f"https://api.github.com/{endpoint}{query}", headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def public_search_total(endpoint, query):
    result = api_json(f"search/{endpoint}", q=f"{query} is:public", per_page=1)
    if result["incomplete_results"]:
        raise ValueError(f"Incomplete GitHub {endpoint} search for {query}")
    return result["total_count"]


def public_commits(author):
    return public_search_total("commits", f"author:{author}")


def update_card(path, total):
    card = ET.parse(path)
    commits = card.find(".//*[@data-testid='commits']")
    description = card.find(".//*[@id='descId']")
    if commits is None or description is None:
        raise ValueError("The statistics service did not return a complete card")
    commits.text = f"{total:,}"
    description.text = re.sub(r"Total (?:public )?[Cc]ommits\s*:\s*[\d,.kKmM]+",
                              f"Total public commits: {total}", description.text)
    card.write(path, encoding="utf-8")


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.tips = {}
        self.tip = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "td" and "ContributionCalendar-day" in attrs.get("class", "").split():
            self.days[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        if tag == "tool-tip":
            self.tip = attrs.get("for")

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip = None

    def handle_data(self, data):
        if self.tip:
            self.tips[self.tip] = self.tips.get(self.tip, "") + data


def parse_calendar(html):
    parser = CalendarParser()
    parser.feed(html)
    parser.close()
    if not parser.days:
        raise ValueError("GitHub contribution calendar contains no days")

    counts = {}
    for key, day in parser.days.items():
        tip = parser.tips.get(key, "").strip()
        count = re.match(r"(No|[0-9][0-9,]*) contributions?\b", tip)
        if count is None:
            raise ValueError(f"GitHub contribution count is missing for {day}")
        raw_count = count[1]
        counts[day] = 0 if raw_count == "No" else int(raw_count.replace(",", ""))
    return counts


def date_range(start, end):
    return (start + offset * ONE_DAY for offset in range((end - start).days + 1))


def contribution_history(user, joined, today):
    counts = {}
    for year in range(joined.year, today.year + 1):
        start = date(year, 1, 1)
        end = min(date(year, 12, 31), today)
        query = urlencode({"from": start, "to": end})
        request = Request(f"https://github.com/users/{user}/contributions?{query}",
                          headers={"Accept-Language": "en-US"})
        with urlopen(request, timeout=30) as response:
            calendar = parse_calendar(response.read().decode("utf-8"))
        for day in date_range(max(start, joined), end):
            if day not in calendar:
                raise ValueError(f"GitHub contribution calendar is missing {day}")
            counts[day] = calendar[day]
    return counts


def streaks(counts):
    current = longest = 0
    last_day = len(counts) - 1
    for index, count in enumerate(counts):
        if count:
            current += 1
            longest = max(longest, current)
        elif index != last_day:
            current = 0
    return current, longest


def public_repo_totals(user):
    stars = forks = 0
    page = 1
    while True:
        repos = api_json(f"users/{user}/repos", type="owner", per_page=100, page=page)
        stars += sum(repo["stargazers_count"] for repo in repos)
        forks += sum(repo["forks_count"] for repo in repos)
        if len(repos) < 100:
            return stars, forks
        page += 1


def card_svg(title, theme):
    root = ET.Element("svg", xmlns=SVG, viewBox=f"0 0 {CARD_WIDTH} {CARD_HEIGHT}",
                      width=str(CARD_WIDTH), height=str(CARD_HEIGHT),
                      role="img", **{"aria-labelledby": "title"})
    ET.SubElement(root, "title", id="title").text = title
    ET.SubElement(root, "rect", x="0.5", y="0.5", width=str(CARD_WIDTH - 1), height=str(CARD_HEIGHT - 1), rx="8",
                  fill=theme["bg"], stroke=theme["border"])
    return root


def resize_language_card(path):
    card = ET.parse(path)
    root = card.getroot()
    background = root.find(f"{{{SVG}}}rect[@data-testid='card-bg']")
    if root.get("width") != str(CARD_WIDTH) or background is None:
        raise ValueError("Unexpected language card dimensions or missing background")
    # Widening happens in the renderer. Extend the viewport equally above and below its content.
    top = (int(root.get("height")) - CARD_HEIGHT) / 2
    root.set("height", str(CARD_HEIGHT))
    root.set("viewBox", f"0 {top:g} {CARD_WIDTH} {CARD_HEIGHT}")
    background.set("y", f"{top + 0.5:g}")
    background.set("height", str(CARD_HEIGHT - 1))
    card.write(path, encoding="utf-8")


def svg_text(root, x, y, text, color, *, size=15, bold=False, anchor="start"):
    ET.SubElement(root, "text", x=str(x), y=str(y), fill=color, **{
        "font-family": "-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif",
        "font-size": str(size), "font-weight": "600" if bold else "400", "text-anchor": anchor,
    }).text = str(text)


def render_metrics(profile, joined, commits, prs, issues, stars, forks, theme):
    root = card_svg("GitHub Metrics", theme)
    svg_text(root, 24, 36, profile["login"], theme["title"], size=22, bold=True)
    svg_text(root, 24, 61, f"Joined GitHub on {joined:%b %d, %Y}", theme["muted"])
    activity = [("Public commits", commits), ("Pull requests opened", prs), ("Issues opened", issues)]
    community = [("Followers", profile["followers"]), ("Following", profile["following"]),
                 ("Public repositories", profile["public_repos"]), ("Stars earned", stars), ("Forks", forks)]
    for x, heading, rows in ((24, "Activity", activity), (320, "Community", community)):
        svg_text(root, x, 91, heading, theme["title"], bold=True)
        for index, (label, value) in enumerate(rows):
            y = 115 + 21 * index
            svg_text(root, x, y, label, theme["muted"])
            svg_text(root, x + 248, y, f"{value:,}", theme["text"], bold=True, anchor="end")
    return ET.tostring(root, encoding="unicode")


def render_streak(current, longest, theme):
    root = card_svg("Contribution Streak", theme)
    for x, label, value in ((165, "Current streak", current), (455, "Longest streak", longest)):
        svg_text(root, x, 103, f"{value:,}", theme["title"], size=30, bold=True, anchor="middle")
        svg_text(root, x, 137, f"{label} (days)", theme["text"], anchor="middle")
    return ET.tostring(root, encoding="unicode")


def render_activity(history, today, theme):
    days = list(date_range(today - (RECENT_DAYS - 1) * ONE_DAY, today))
    counts = [history.get(day, 0) for day in days]
    root = card_svg("Contribution Activity", theme)
    svg_text(root, 24, 34, "Contribution Activity", theme["title"], size=21, bold=True)

    left, right, top, bottom = 58, 578, 64, 182
    tick_step = max(1, (max(counts) + 3) // 4)
    for tick in range(5):
        y = bottom - tick * (bottom - top) / 4
        ET.SubElement(root, "line", x1=str(left), x2=str(right), y1=str(y), y2=str(y), stroke=theme["border"])
        svg_text(root, left - 9, y + 4, f"{tick * tick_step:,}", theme["muted"], size=13, anchor="end")

    points = []
    for index, (day, count) in enumerate(zip(days, counts)):
        x = left + index * (right - left) / (RECENT_DAYS - 1)
        y = bottom - count * (bottom - top) / (tick_step * 4)
        points.append(f"{x:.2f},{y:.2f}")
        if index % 10 == 0:
            svg_text(root, x, 207, f"{day:%b %d}", theme["muted"], size=13, anchor="middle")
    ET.SubElement(root, "polyline", points=" ".join(points), fill="none", stroke=theme["green"],
                  **{"stroke-width": "2.5", "stroke-linecap": "round", "stroke-linejoin": "round"})
    return ET.tostring(root, encoding="unicode")


if __name__ == "__main__":
    user = "xiaodaitaishuai1"
    dist = Path("dist")
    today = datetime.now(timezone(timedelta(hours=8))).date()
    profile = api_json(f"users/{user}")
    joined = date.fromisoformat(profile["created_at"][:10])
    total = public_commits(user)
    prs = public_search_total("issues", f"author:{user} is:pr")
    issues = public_search_total("issues", f"author:{user} is:issue")
    stars, forks = public_repo_totals(user)
    history = contribution_history(user, joined, today)
    current, longest = streaks([history[day] for day in date_range(joined, today)])
    print(f"Public commits for {user}: {total}", flush=True)

    ET.register_namespace("", SVG)
    for suffix, theme in THEMES.items():
        update_card(dist / f"stats{suffix}.svg", total)
        resize_language_card(dist / f"languages{suffix}.svg")
        cards = {
            "metrics": render_metrics(profile, joined, total, prs, issues, stars, forks, theme),
            "streak": render_streak(current, longest, theme),
            "activity": render_activity(history, today, theme),
        }
        for name, svg in cards.items():
            (dist / f"{name}{suffix}.svg").write_text(svg, encoding="utf-8")
