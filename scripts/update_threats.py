#!/usr/bin/env python3
"""Rank defensive cyber incident reports; never infer confirmation from a headline."""
import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from update_news import get_text, parse_date, host_ok
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data/threat_intel.json"
CURATED = ROOT / "data/threat_curated.json"
SOURCES = [
    ("BreachNews", "https://breachnews.com/feed/", "breachnews.com"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/", "bleepingcomputer.com"),
    ("The Record", "https://therecord.media/feed", "therecord.media"),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews", "thehackernews.com"),
]
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_MIRROR = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
KEV_PAGE = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
CVE = re.compile(r"CVE-\d{4}-\d{4,}", re.I)
INCIDENT = re.compile(r"\b(?:breach(?:ed|es)?|ransomware|data (?:theft|leak|stolen)|stole|stolen|cyberattack|cyber attack|intrusion|compromised|actively exploited|exploited in the wild|zero.day|exploitation|exploits?|attack campaign|extortion)\b", re.I)
EXCLUDE = re.compile(r"webinar|sponsored|newsletter|roundup|week in review|predictions|how to|guide to|podcast|training|arrested|sentenced|arrest|indicted", re.I)
CLAIM = re.compile(r"\b(?:claims?|alleg(?:ed|edly|es)|purported|threatens? to leak)\b", re.I)
SCOPE = re.compile(r"\b(?:million|billion|customers?|healthcare|hospital|government|critical infrastructure|cloud|enterprise|supply.chain|supplier|identity|vpn|firewall|endpoint|virtualization|management console|saas|bank|payment|telecom|zero.day|microsoft|google|apple|aws|citrix|vmware|fortinet|cisco|oracle|salesforce)\b", re.I)
HIGH = re.compile(r"\b(?:million|billion|critical infrastructure|actively exploited|exploited in the wild|zero.day|customer data|supply.chain|source code|credentials?|hospital|authentication bypass|remote code execution)\b", re.I)
STOP = set("the a an to in on of and for from by with after over as at how its their new says report reports confirms warns cyber security data breach attack ransomware hackers hacker stolen stole claims company group".split())

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "CyberGRCRadar-ThreatIntel/1.0", "Accept": "application/rss+xml, application/atom+xml, application/json, application/xml"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return response.read(8_000_000)

def recent(value, today, days=30):
    d = parse_date(value)
    return d is not None and 0 <= (today-d).days <= days

def score(item):
    caps = {"impact": 40, "scope": 30, "urgency": 20, "confidence": 10}
    return sum(max(0, min(caps[k], int(item["factors"].get(k, 0)))) for k in caps)

def classify(title):
    t = title.lower()
    if not INCIDENT.search(t) or EXCLUDE.search(t):
        return None
    claimed = bool(CLAIM.search(t))
    if claimed:
        category = "Ransomware claim" if "ransomware" in t or "extortion" in t else "Data breach"
    elif re.search(r"exploit|zero.day|\bcve\b", t) and not re.search(r"\b(?:stole|stolen|breach|data theft)\b", t):
        category = "Exploited vulnerability" if re.search(r"actively exploited|exploited in the wild|exploitation (?:observed|confirmed)|under attack|exploited", t) else "Vulnerability"
    elif "ransomware" in t:
        category = "Ransomware"
    elif re.search(r"breach|leak|stole|stolen|data theft", t):
        category = "Data breach"
    else:
        category = "Cyber incident"
    # Keep opaque or low-context headlines out, even if they name a threat.
    if not SCOPE.search(t) and not HIGH.search(t) and not claimed:
        return None
    # RSS evidence is a report, not independent confirmation.
    status = "Unverified claim" if claimed else "Reported"
    factors = {"impact": 29 if HIGH.search(t) else 24, "scope": 25 if SCOPE.search(t) else 14,
               "urgency": 18 if re.search(r"actively exploited|exploited in the wild|zero.day|ongoing", t) else 12,
               "confidence": 0 if claimed else 6}
    impact = {
        "Exploited vulnerability": "Check whether affected products are in use and assess patch and detection priorities.",
        "Vulnerability": "Review affected assets and available vendor mitigations; verify whether exploitation is documented.",
        "Data breach": "Review third-party exposure and determine whether customer, workforce or business records are affected.",
        "Ransomware claim": "Monitor for confirmation and assess possible supplier disruption. Scope remains unverified.",
        "Ransomware": "Check dependencies, supplier continuity and incident-response readiness.",
        "Cyber incident": "Review affected services, dependencies and relevant security controls."
    }[category]
    return category, status, factors, impact

def read_rss(source, today):
    name, url, host = source
    root = ET.fromstring(fetch(url))
    nodes = root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry")
    found = []
    for node in nodes[:100]:
        title = get_text(node, ["title", "{http://www.w3.org/2005/Atom}title"])
        link = get_text(node, ["link"])
        # FeedBurner original link is preferable to tracking redirects.
        original = get_text(node, ["{http://rssnamespace.org/feedburner/ext/1.0}origLink"])
        if original:
            link = original
        if not link:
            for el in node.findall("{http://www.w3.org/2005/Atom}link"):
                if el.get("rel", "alternate") == "alternate":
                    link = el.get("href", "")
                    break
        date = get_text(node, ["pubDate", "{http://www.w3.org/2005/Atom}published", "{http://www.w3.org/2005/Atom}updated", "{http://purl.org/dc/elements/1.1/}date"])
        if not host_ok(link, host) or not recent(date, today):
            continue
        info = classify(title)
        if not info:
            continue
        category, status, factors, impact = info
        link = urllib.parse.urlunsplit(urllib.parse.urlsplit(link)._replace(fragment=""))
        found.append({"id": "rss-"+hashlib.sha256(link.encode()).hexdigest()[:18],
                      "title": title[:240], "organization": "", "date": parse_date(date).isoformat(),
                      "category": category, "status": status, "summary": "",
                      "impact": impact, "factors": factors, "cves": CVE.findall(title.upper()),
                      "sources": [{"name": name, "url": link}]})
    return found

def read_kev(today):
    try:
        data = json.loads(fetch(KEV))
    except Exception:
        data = json.loads(fetch(KEV_MIRROR))
    groups = {}
    for row in data["vulnerabilities"]:
        if not recent(row["dateAdded"], today, 14):
            continue
        vendor, day = row["vendorProject"], row["dateAdded"]
        groups.setdefault((vendor, day), []).append(row)
    result = []
    for (vendor, day), rows in groups.items():
        ids = sorted({r["cveID"] for r in rows})
        products = ", ".join(sorted({r["product"] for r in rows}))
        high = bool(HIGH.search(" ".join(r["vulnerabilityName"] for r in rows)))
        known_ransomware = any(r.get("knownRansomwareCampaignUse") == "Known" for r in rows)
        due = min((r.get("dueDate", "9999-12-31") for r in rows), default="")
        count = len(ids)
        result.append({"id":"kev-"+hashlib.sha256((vendor+day).encode()).hexdigest()[:18],
                       "title": f"{vendor}: {count} known exploited "+("vulnerability" if count==1 else "vulnerabilities"),
                       "organization":vendor,"date":day,"category":"Exploited vulnerability","status":"Confirmed",
                       "summary": f"CISA added {products} to its known exploited vulnerabilities catalog. "+", ".join(ids[:8]) + ".",
                       "impact":"Review affected assets and remediation evidence. CISA catalog due date: "+due+" (where applicable).",
                       "factors":{"impact":36 if high or known_ransomware else 30, "scope":25 if SCOPE.search(vendor+" "+products) else 18, "urgency":20, "confidence":10},
                       "cves":ids,"sources":[{"name":"CISA KEV","url":KEV_PAGE+"?search_api_fulltext="+ids[0]}]})
    return result

def words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP

def canonical(url):
    u=urllib.parse.urlsplit(url)
    params=[(k,v) for k,v in urllib.parse.parse_qsl(u.query) if not k.startswith("utm_") and k not in ("trk","fbclid","m")]
    return (u.netloc.lower().removeprefix("www."), u.path.rstrip("/"), tuple(sorted(params)))

def is_duplicate(a,b):
    if set(a.get("cves",[])) & set(b.get("cves",[])) and (a["category"]==b["category"] or {a["category"],b["category"]}=={"Vulnerability","Exploited vulnerability"}):
        return True
    if any(canonical(x["url"])==canonical(y["url"]) for x in a["sources"] for y in b["sources"]):
        return True
    for primary, other in ((a,b),(b,a)):
        t=other["title"].lower()
        if any(all(term.lower() in t for term in group) for group in primary.get("aliases",[])):
            return True
    if abs((parse_date(a["date"])-parse_date(b["date"])).days)>5 or a["category"]!=b["category"]:
        return False
    x,y=words(a["title"]),words(b["title"])
    return bool(len(x&y)>=3 and len(x&y)/max(1,len(x|y))>=.48)

def merge(items, today):
    results=[]
    for source in items:
        if not recent(source["date"],today):
            continue
        item=dict(source, score=score(source))
        item["sources"]=[dict(s) for s in source["sources"]]
        old=next((x for x in results if is_duplicate(x,item)),None)
        if old:
            seen={canonical(s["url"]) for s in old["sources"]}
            for s in item["sources"]:
                if canonical(s["url"]) not in seen and len(old["sources"])<5:
                    old["sources"].append(s)
                    seen.add(canonical(s["url"]))
            continue
        results.append(item)
    return sorted(results,key=lambda x:(-x["score"],-parse_date(x["date"]).toordinal(),x["id"]))[:60]

def main():
    today=dt.datetime.now(dt.timezone.utc).date()
    curated=json.loads(CURATED.read_text())
    previous=json.loads(DEST.read_text()) if DEST.exists() else {"items":[]}
    fresh=[]
    errors=[]
    ok=0
    for source in SOURCES:
        try:
            fresh.extend(read_rss(source,today))
            ok+=1
        except Exception as e:
            errors.append(source[0]+": "+type(e).__name__)
    try:
        fresh.extend(read_kev(today))
        ok+=1
    except Exception as e:
        errors.append("CISA KEV: "+type(e).__name__)
    if not ok and DEST.exists():
        print("All sources unavailable, retaining previous snapshot. "+", ".join(errors))
        return
    # Prefer curated, current official entries, then prior entries only as fallback.
    fresh.sort(key=lambda x:(-score(x),x["id"]))
    ranked=merge(curated+fresh+previous["items"], today)
    new={"updated":today.isoformat(),"sourcesChecked":ok,"sourcesTotal":len(SOURCES)+1,"items":ranked}
    if new!=previous:
        DEST.write_text(json.dumps(new,indent=2,ensure_ascii=False)+"\n")
    print(f"Published {len(ranked)} incidents; {ok}/{len(SOURCES)+1} sources checked. "+", ".join(errors))

if __name__=="__main__":
    main()
