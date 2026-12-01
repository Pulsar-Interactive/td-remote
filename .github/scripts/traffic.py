"""Save GitHub traffic for this repo before GitHub drops it (it keeps 14 days).

Writes CSVs into the folder given as the first argument (the traffic-data branch):
  views.csv      date, views, unique_visitors        (one row per day, upserted)
  clones.csv     date, clones, unique_cloners        (one row per day, upserted)
  referrers.csv  snapshot_date, referrer, views, unique_visitors   (14-day totals, one snapshot a day)
  paths.csv      snapshot_date, path, views, unique_visitors       (14-day totals, one snapshot a day)
  downloads.csv  snapshot_date, release, asset, download_count     (all-time totals)
  repo.csv       snapshot_date, stars, forks, watchers

Needs TRAFFIC_TOKEN: a fine-grained token with read-only "Administration" (traffic) and
"Contents"/"Metadata" access to this repo. GITHUB_TOKEN can't read traffic.
"""
import csv, datetime, json, os, sys, urllib.request

REPO = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ["TRAFFIC_TOKEN"]
OUT = sys.argv[1]
TODAY = datetime.date.today().isoformat()


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}{path}",
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def read(name):
    p = os.path.join(OUT, name)
    if not os.path.exists(p):
        return []
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def write(name, fields, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def upsert_daily(name, items, count_key, unique_key):
    # GitHub's recent days keep changing until the day closes, so the newest reading wins.
    rows = {r["date"]: r for r in read(name)}
    for it in items:
        d = it["timestamp"][:10]
        rows[d] = {"date": d, count_key: it["count"], unique_key: it["uniques"]}
    write(name, ["date", count_key, unique_key], [rows[k] for k in sorted(rows)])


def snapshot(name, fields, new_rows):
    rows = [r for r in read(name) if r["snapshot_date"] != TODAY] + new_rows
    write(name, fields, rows)


upsert_daily("views.csv", api("/traffic/views")["views"], "views", "unique_visitors")
upsert_daily("clones.csv", api("/traffic/clones")["clones"], "clones", "unique_cloners")

snapshot("referrers.csv", ["snapshot_date", "referrer", "views", "unique_visitors"],
         [{"snapshot_date": TODAY, "referrer": r["referrer"], "views": r["count"], "unique_visitors": r["uniques"]}
          for r in api("/traffic/popular/referrers")])
snapshot("paths.csv", ["snapshot_date", "path", "views", "unique_visitors"],
         [{"snapshot_date": TODAY, "path": p["path"], "views": p["count"], "unique_visitors": p["uniques"]}
          for p in api("/traffic/popular/paths")])

dl = []
for rel in api("/releases?per_page=100"):
    for a in rel.get("assets", []):
        dl.append({"snapshot_date": TODAY, "release": rel["tag_name"], "asset": a["name"],
                   "download_count": a["download_count"]})
snapshot("downloads.csv", ["snapshot_date", "release", "asset", "download_count"], dl)

info = api("")
snapshot("repo.csv", ["snapshot_date", "stars", "forks", "watchers"],
         [{"snapshot_date": TODAY, "stars": info["stargazers_count"], "forks": info["forks_count"],
           "watchers": info["subscribers_count"]}])

print(f"Saved traffic for {REPO} on {TODAY}: {sum(int(d['download_count']) for d in dl)} downloads in total")
