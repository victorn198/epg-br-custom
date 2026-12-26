import datetime as dt, gzip, json, pathlib, xml.etree.ElementTree as ET
from refresh import moment, PLACEHOLDER, ROOT
p=ROOT/"guide.xml"; report=json.loads((ROOT/"coverage.json").read_text())
root=ET.parse(p).getroot(); assert root.tag=="tv"
channels=root.findall("channel"); ids={x.get("id") for x in channels}
assert len(ids)==len(channels)
names=set((ROOT/"channels.txt").read_text().splitlines())
for c in channels:
    n=c.findtext("display-name")
    assert n in names
    assert c.get("id")=="BR: "+n
    assert c.get("id") in [v.text for v in c.findall("display-name")]
assert gzip.decompress((ROOT/"guide.xml.gz").read_bytes())==p.read_bytes()
last={}; count=0; active=set(); now=dt.datetime.fromisoformat(report["updated_at"])
for x in root.findall("programme"):
    cid=x.get("channel");a,b=moment(x.get("start")),moment(x.get("stop"))
    assert cid in ids and a<b
    assert b>=now-dt.timedelta(days=7) and a<now+dt.timedelta(days=7)
    assert cid not in last or a>=last[cid]
    title=x.findtext("title");assert title and not PLACEHOLDER.search(title)
    assert x.get("start").endswith(" -0300") and x.get("stop").endswith(" -0300")
    assert len(list(x))==1 and x[0].tag=="title"
    last[cid]=b;count+=1
    if a<=now<b:active.add(cid)
assert count==report["programmes"]
assert len(active)==report["active_unique_names"]
assert len(active)>=1
print(f"XMLTV validated: {len(ids)} unique labels, {count} time slots, {len(active)} now")
