"""Refresh only public statistics. Run from the profile repository root."""
from datetime import date, timedelta
from pathlib import Path
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET

USER = "MahathiKadiyala"
CARDS = "https://github-profile-summary-cards.vercel.app/api/cards/"
ET.register_namespace("", "http://www.w3.org/2000/svg")


def fetch(url):
    args = ["curl", "-fsS", "--retry", "2", "--max-time", "35"]
    if url.startswith("https://api.github.com/") and os.getenv("GH_TOKEN"):
        args.extend(["-H", "Authorization: Bearer " + os.environ["GH_TOKEN"]])
    return subprocess.check_output(args + [url]).decode("utf8")


def public_stars():
    stars = 0
    page = 1
    while True:
        repos = json.loads(fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}"))
        if not isinstance(repos, list) or (not repos and page == 1):
            raise ValueError("Missing public repositories")
        stars += sum(repo["stargazers_count"] for repo in repos if not repo["private"])
        if len(repos) < 100:
            return stars
        page += 1


def card(kind, stars=None):
    query = f"?username={USER}&theme=github"
    if kind == "repos-per-language":
        query += "&exclude=C%2B%2B"
    root = ET.fromstring(fetch(CARDS + kind + query))
    for node in root.iter():
        if node.tag.split("}")[-1] not in {"svg","g","path","text","rect","style"}:
            raise ValueError("Unexpected SVG element")
        if any(k not in {"width","height","viewBox","class","x","y","rx","ry","fill","stroke","stroke-width","stroke-opacity","transform","style","fill-rule","d"} for k in node.attrib):
            raise ValueError("Unexpected SVG attribute")
    labels = list(root.findall(".//{*}text"))
    if kind == "stats":
        if labels[1].text != "Total Stars:" or len(labels) != 11:
            raise ValueError("Unexpected statistics layout")
        for item in labels[-5:]:
            int(item.text)
        labels[6].text = str(stars)
    elif len(labels) < 2 or labels[0].text != "Top Languages by Repo":
        raise ValueError("Missing language chart")
    return ET.tostring(root, encoding="unicode")


def graph():
    html = fetch(f"https://github.com/users/{USER}/contributions")
    counts = {key: int(n) if n != "No" else 0 for key, n in re.findall(
        r'<tool-tip[^>]* for="([^"]+)"[^>]*>(No|\d+) contributions? on', html)}
    days = sorted((date.fromisoformat(day), counts[key]) for day, key in
                  re.findall(r'data-date="([\d-]+)" id="([^"]+)"', html))
    total = sum(n for _, n in days)
    heading = re.search(r'([\d,]+)\s+contributions?\s+in the last year', html)
    if not heading or int(heading[1].replace(",", "")) != total or len(days) < 365:
        raise ValueError("Calendar does not match public GitHub total")
    start, end = days[0][0], days[-1][0]
    if any(day != start + timedelta(days=i) for i, (day, _) in enumerate(days)):
        raise ValueError("Missing days")
    weeks = [sum(n for _, n in days[i:i+7]) for i in range(0,len(days),7)]
    ceiling = max(10, ((max(weeks)+9)//10)*10)
    def x(i):
        return 56 + 854*i/(len(weeks)-1)
    def y(n):
        return 202 - 116*n/ceiling
    points = " ".join(f"{x(i):.2f},{y(n):.2f}" for i,n in enumerate(weeks))
    period = f"{start:%b %d, %Y} – {end:%b %d, %Y}"
    svg = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="936" height="248" viewBox="0 0 936 248" font-family="Segoe UI, Arial, sans-serif">
    <rect x="1" y="1" width="934" height="246" rx="12" fill="white" stroke="#d9e2ee"/>
    <text x="24" y="37" fill="#0969da" font-size="23" font-weight="bold">{total:,} contributions</text>
    <text x="910" y="36" text-anchor="end" fill="#526172" font-size="14">{period}</text>
    <text x="24" y="61" fill="#526172" font-size="14">Weekly totals from the public GitHub calendar</text>
    <defs><linearGradient id="area" x2="0%" y2="100%"><stop stop-color="#1675d1" stop-opacity=".42"/><stop offset="1" stop-color="#1675d1" stop-opacity=".02"/></linearGradient></defs>"""]
    for n in [0,ceiling//2,ceiling]:
        svg.append(f'<path d="M56 {y(n)}H910" stroke="#d9e2ee"/><text x="44" y="{y(n)+4}" text-anchor="end" font-size="12" fill="#526172">{n}</text>')
    svg.append(f'<polygon points="56,202 {points} 910,202" fill="url(#area)"/><polyline points="{points}" fill="none" stroke="#1675d1" stroke-width="2.6" stroke-linejoin="round"/>')
    for i,(day,_) in enumerate(days):
        if day.day == 1 and i < 365:
            svg.append(f'<text x="{min(910,x(i/7)):.2f}" y="227" font-size="13" text-anchor="middle" fill="#526172">{day:%b}</text>')
    return "\n".join(svg + ["</svg>"])


if __name__ == "__main__":
    cards = {"stats": card("stats", public_stars()),
             "languages": card("repos-per-language"), "contributions": graph()}
    for data in cards.values():
        ET.fromstring(data)
        if re.search(r"@|mailto:|javascript:|https?://(?!www.w3.org/2000/svg)|expression\(",data,re.I):
            raise ValueError("Unexpected external content")
    for name,data in cards.items():
        Path(f"assets/github-{name}.svg").write_text(data + "\n", encoding="utf8")
