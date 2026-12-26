"""Refresh XMLTV using public schedule metadata only. No streams or credentials."""
from __future__ import annotations
import argparse, collections, datetime as dt, gzip, json, pathlib, re, unicodedata
import urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parent
LOCAL=ZoneInfo("America/Sao_Paulo")
SOURCES={
 "vinny":"https://raw.githubusercontent.com/vinnyoliveira/epg-br/main/epg-lite.xml.gz",
 "claro":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/claro.xml",
 "epgpw":"https://epg.pw/xmltv/epg_BR.xml.gz",
 "vivo":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/vivoplay.xml",
 "globo":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/globo.xml",
 "sports":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/epg.xml",
 "xsports":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/xsports.xml",
 "globoint":"https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/globo-internacional.xml",
}
# Explicit aliases, checked against source names. Never infer a city or a
# successor network for an ambiguous regional/retired channel.
ALIASES={
 "GLOBO TV TEM SOROCABA":["TV TEM Sorocaba"],
 "GLOBO RPC TV":["Globo RPC"],
 "GLOBO TV TEM BAURU":["TV TEM Bauru"],
 "GLOBO TV TRIBUNA SANTOS":["TV Tribuna Santos"],
 "GLOBO TV TEM SÃO JOSÉ DO RIO PRETO":["TV TEM São José do Rio Preto"],
 "GLOBO TV BAHIA":["TV Bahia"],
 "GLOBO ANHANGUERA GOIANIA":["TV Anhanguera Goiânia"],
 "RECORD SP HD":["Record"],
 "RIT TV HD":["RIT"],
 "CANAL SONY HD":["Sony Channel"],
 "RECORD (NA)":["Record"],
 "BAND NEWS (NA)":["Band News"],
}
# "(NA)" signals an unclear variant: do not assume its schedule.
for ambiguous in ("RECORD (NA)","BAND NEWS (NA)"): ALIASES.pop(ambiguous,None)
PLACEHOLDER=re.compile(r"programa[cç][aã]o\s*(?:n[aã]o|indispon[ií]vel|a definir|em breve)|sem (?:programa[cç][aã]o|informa[cç][aã]o)|^comunicado importante$|^tba$|^to be announced$|^off air$|^no (?:program|schedule)",re.I)
def norm(s):
    s=unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower()
    s=re.sub(r"^br:\s*","",s)
    s=re.sub(r"\b(?:hd|fhd|uhd|4k|hevc|raw|sd)\b","",s)
    return re.sub(r"[^a-z0-9]","",s)
def moment(s):
    return dt.datetime.strptime(s[:20],"%Y%m%d%H%M%S %z").astimezone(dt.timezone.utc)
def stamp(t): return t.astimezone(LOCAL).strftime("%Y%m%d%H%M%S %z")
def get_source(item, cache=None):
    name,url=item
    try:
        if cache:
            p=cache/(name+(".xml.gz" if url.endswith(".gz") else ".xml"))
            if not p.exists():return name,None,"not in local cache"
            b=p.read_bytes()
        else:
            with urllib.request.urlopen(url,timeout=40) as r:b=r.read(80_000_001)
        if len(b)>80_000_000:raise ValueError("oversized compressed source")
        if b[:2]==b"\x1f\x8b":
            import io
            with gzip.GzipFile(fileobj=io.BytesIO(b)) as gz:b=gz.read(100_000_001)
        if len(b)>100_000_000:raise ValueError("oversized XML")
        if b"<!ENTITY" in b.upper():raise ValueError("entity declarations forbidden")
        root=ET.fromstring(b)
        if root.tag!="tv":raise ValueError("not XMLTV")
        return name,root,None
    except Exception as ex:return name,None,str(ex)
def extract(root,lo,hi):
    index=collections.defaultdict(set); ids={}; programmes=collections.defaultdict(list)
    for c in root.findall("channel"):
        cid=c.get("id"); names=[(n.text or "").strip() for n in c.findall("display-name")]
        if not cid:continue
        ids[cid]=names
        for n in names:
            if norm(n):index[norm(n)].add(cid)
    for p in root.findall("programme"):
        cid=p.get("channel")
        if cid not in ids:continue
        try:a,b=moment(p.get("start")),moment(p.get("stop"))
        except (TypeError,ValueError):continue
        title=(p.findtext("title") or "").strip()
        if not title or PLACEHOLDER.search(title) or b<=a or b<=lo or a>=hi:continue
        programmes[cid].append((a,b,title))
    return index,ids,programmes
def no_overlap(items):
    kept=[]
    for a,b,t in sorted(set(items),key=lambda p:(p[0],p[1],p[2])):
        if kept and a<kept[-1][1]:continue
        kept.append((a,b,t))
    return kept
def resolve(name,sources,now):
    # Exact normalized names and manually reviewed aliases. Prefer feeds with
    # a programme at the current time, then the longest future coverage.
    candidates=[]
    for rank,(source,(index,ids,programmes)) in enumerate(sources.items()):
        matches=set()
        for alias in [name,*ALIASES.get(name,[])]:
            matches |= index.get(norm(alias),set())
        if len(matches)>1:
            # A duplicate alias alone is insufficient: prefer literal source
            # ID only if known exact duplicate feed, or leave it for another source.
            preferred={"VIVA HD":"CanalViva.br","COMBATE HD":"COMBATE HD"}.get(name)
            matches={preferred} if preferred in matches else set()
        for cid in matches:
            ps=no_overlap(programmes[cid])
            now_on=any(a<=now<b for a,b,_ in ps)
            future=[p for p in ps if p[1]>now]
            if not future:continue
            horizon=max(p[1] for p in future)
            candidates.append((now_on,-rank,horizon,len(future),source,cid,ps,ids[cid]))
    if not candidates:return None
    return max(candidates,key=lambda x:x[:4])
def produce(cache=None,output=None,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    lo=now-dt.timedelta(days=7);hi=now+dt.timedelta(days=7)
    output=output or ROOT/"guide.xml"
    names=(ROOT/"channels.txt").read_text().splitlines()
    unique=list(dict.fromkeys(x.strip() for x in names if x.strip()))
    sources={}; health={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for src,r,err in pool.map(lambda x:get_source(x,cache),SOURCES.items()):
            if r is None:health[src]={"error":err};continue
            idx,ids,ps=extract(r,lo,hi);sources[src]=(idx,ids,ps)
            health[src]={"channels":len(ids),"with_non_placeholder_programmes":len(ps)}
    if not sources:raise RuntimeError("No usable schedule sources; keep previous output")
    prev=collections.defaultdict(list)
    if output.exists():
        root=ET.parse(output).getroot()
        _,_,prev=extract(root,lo,hi)
    guide=ET.Element("tv",{"generator-info-name":"epg-br-custom"})
    all_rows=[]; details=[]; active=0
    for name in unique:
        channel_id="BR: "+name
        found=resolve(name,sources,now)
        old=no_overlap(prev[channel_id])
        if found:
            is_current,_,horizon,_,src,cid,new,source_names=found
            # Prefer freshly fetched listing in its valid window; preserve
            # already aired items outside that window, never create slots.
            first=min(p[0] for p in new)
            rows=no_overlap([p for p in old if p[1]<=first]+new)
        else:
            src=cid=None;source_names=[];rows=old
        if not rows:
            details.append({"name":name,"status":"no_verified_schedule"});continue
        # XMLTV accepts string channel IDs. Both exact edited and original
        # names are available as display-name aliases, plus upstream names/ID.
        channel=ET.SubElement(guide,"channel",{"id":channel_id})
        for label in dict.fromkeys([name,channel_id,*source_names,*([cid] if cid else [])]):
            if label:ET.SubElement(channel,"display-name",{"lang":"pt"}).text=label
        all_rows.extend((channel_id,*p) for p in rows)
        status="current" if any(a<=now<b for a,b,_ in rows) else "no_current_programme"
        active+=status=="current"
        details.append({"name":name,"status":status,"source":src,"source_id":cid,
                        "programmes":len(rows),"first":stamp(rows[0][0]),"last":stamp(rows[-1][1])})
    if active<1:raise RuntimeError("No current programmes; keep previous output")
    for cid,a,b,title in sorted(all_rows,key=lambda x:(x[0],x[1])):
        p=ET.SubElement(guide,"programme",{"start":stamp(a),"stop":stamp(b),"channel":cid})
        ET.SubElement(p,"title",{"lang":"pt"}).text=title
    out=ET.tostring(guide,encoding="utf-8",xml_declaration=True)
    if len(out)>30_000_000:raise RuntimeError("Unexpectedly large guide")
    # Withhold a large regression, keeping the last successful file.
    if prev and active < sum(any(a<=now<b for a,b,_ in ps) for ps in prev.values())*.65:
        raise RuntimeError("Large coverage regression; previous guide kept")
    output.write_bytes(out)
    gz=output.with_suffix(".xml.gz");gz.write_bytes(gzip.compress(out,mtime=0))
    counts=collections.Counter(x["status"] for x in details)
    report={"updated_at":now.isoformat(),"entries":len(names),"unique_names":len(unique),
            "active_unique_names":active,"active_entries":sum(x["status"]=="current" for x in details for _ in range(names.count(x["name"]))),
            "programmes":len(all_rows),"statuses":dict(counts),"sources":health,"channels":details}
    output.with_name("coverage.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("channels","sources")},ensure_ascii=False))
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--cache",type=pathlib.Path);p.add_argument("--output",type=pathlib.Path)
    a=p.parse_args();produce(a.cache,a.output)
