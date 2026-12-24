"""Build scores_latest.json: ESPN finals and live scores for the last 3 days.

Why (12/23): cloud scheduled tasks cannot reach ESPN (network allowlist) and the
TinyFish page reader has a daily cap, so grading jobs left picks ungraded and
emailed 'NOT DONE'. This runs inside GitHub Actions (ESPN reachable) and the
tasks read the result from raw.githubusercontent.com with curl.
"""
import json, sys, urllib.request, datetime as dt

LEAGUES = [
    ("nfl", "football/nfl", ""),
    ("cfb", "football/college-football", "&groups=80"),
    ("nba", "basketball/nba", ""),
    ("cbb", "basketball/mens-college-basketball", "&groups=50"),
    ("nhl", "hockey/nhl", ""),
]
UA = {"User-Agent": "Mozilla/5.0 game-watch scores"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def team(c):
    t = c.get("team", {})
    return {
        "abbr": t.get("abbreviation"),
        "name": t.get("displayName"),
        "score": c.get("score"),
        "lines": [l.get("value") for l in c.get("linescores", []) or []],
    }


def main():
    now = dt.datetime.utcnow()
    et_today = (now - dt.timedelta(hours=5)).date()
    days = [et_today - dt.timedelta(days=i) for i in range(3)]
    out = {"generated": now.strftime("%Y-%m-%dT%H:%MZ"), "games": [], "errors": []}
    for key, path, extra in LEAGUES:
        for d in days:
            url = (f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard"
                   f"?dates={d:%Y%m%d}&limit=400{extra}")
            try:
                data = get(url)
            except Exception as e:  # keep going; report the gap
                out["errors"].append(f"{key} {d}: {e}")
                continue
            for ev in data.get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                cs = comp.get("competitors", [])
                home = next((c for c in cs if c.get("homeAway") == "home"), None)
                away = next((c for c in cs if c.get("homeAway") == "away"), None)
                if not home or not away:
                    continue
                st = comp.get("status", ev.get("status", {})).get("type", {})
                out["games"].append({
                    "league": key,
                    "id": ev.get("id"),
                    "date_et": str(d),
                    "start_utc": ev.get("date"),
                    "name": ev.get("shortName"),
                    "state": st.get("state"),
                    "final": bool(st.get("completed")),
                    "detail": st.get("shortDetail"),
                    "away": team(away),
                    "home": team(home),
                })
    seen, uniq = set(), []
    for g in out["games"]:
        if g["id"] in seen:
            continue
        seen.add(g["id"])
        uniq.append(g)
    out["games"] = uniq
    out["counts"] = {k: sum(1 for g in uniq if g["league"] == k) for k, _, _ in LEAGUES}
    out["finals"] = sum(1 for g in uniq if g["final"])
    # SELFTEST: never overwrite a good board with an empty one
    if len(uniq) < 5:
        print("SELFTEST FAIL: only", len(uniq), "games;", out["errors"])
        sys.exit(1)
    with open("scores_latest.json", "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print("SELFTEST OK", out["counts"], "finals", out["finals"], "errors", len(out["errors"]))


if __name__ == "__main__":
    main()
