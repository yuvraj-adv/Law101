"""Parallel evidence discovery and local dossiers. No legal validity is inferred."""
import concurrent.futures as cf
import csv, hashlib, html, io, ipaddress, json, os, re, socket, threading, time
import urllib.parse as up
import urllib.request as ur
import urllib.error
import urllib.robotparser
import uuid, zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

CATALOG=json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8-sig"))
ROOT=Path(os.getenv("LEGAL_DOSSIERS","dossiers")).resolve()
AGENT="LegalResearchMCP/0.1"
def now(): return datetime.now(timezone.utc).isoformat()
def save(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
def allowed(url,domains):
    p=up.urlsplit(url)
    h=p.hostname or ""
    return p.scheme=="https" and not p.username and not p.password and p.port in (None,443) and any(h==d or h.endswith("."+d) for d in domains)
def canonical(url):
    p=up.urlsplit(url)
    q=[(k,v) for k,v in up.parse_qsl(p.query,keep_blank_values=True) if not k.startswith("utm_") and k not in {"gclid","fbclid"}]
    return up.urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path or "/",up.urlencode(sorted(q)),""))
class NoRedirect(ur.HTTPRedirectHandler):
    def redirect_request(self,*args): raise ValueError("Redirect refused; inspect publisher link manually")
OPENER=ur.build_opener(NoRedirect())
def get(url,domains,headers=None,limit=15*1024*1024):
    if not allowed(url,domains): raise ValueError("Publisher domain not allowed")
    for a in socket.getaddrinfo(up.urlsplit(url).hostname,443,type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(a[4][0]).is_global: raise ValueError("Non-public destination refused")
    with OPENER.open(ur.Request(url,headers={"User-Agent":AGENT,**(headers or {})}),timeout=20) as response:
        data=response.read(limit+1)
        if len(data)>limit: raise ValueError("Document too large")
        return data,response.headers.get_content_type()
class BraveSearch:
    def __init__(self):
        self.key=os.getenv("BRAVE_SEARCH_API_KEY")
        if not self.key: raise RuntimeError("Set BRAVE_SEARCH_API_KEY before running live research")
        self.lock=threading.Lock(); self.last=0
        self.interval=max(0,float(os.getenv("SEARCH_INTERVAL_SECONDS","1.1")))
    def search(self,query,domain,count):
        with self.lock:
            time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
            self.last=time.monotonic()
        url="https://api.search.brave.com/res/v1/web/search?"+up.urlencode({"q":f"{query} site:{domain}","count":count,"text_decorations":"false"})
        raw,_=get(url,["api.search.brave.com"],{"Accept":"application/json","X-Subscription-Token":self.key},2*1024*1024)
        return json.loads(raw).get("web",{}).get("results",[])
class Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.skip=0; self.buf=[]; self.blocks=[]
    def flush(self):
        s=" ".join(" ".join(self.buf).split())
        if len(s)>35: self.blocks.append(s)
        self.buf=[]
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","nav","footer","header","aside"}: self.skip+=1
        if tag in {"p","div","article","section","li","h1","h2","br"}: self.flush()
    def handle_endtag(self,tag):
        if tag in {"script","style","nav","footer","header","aside"}: self.skip=max(0,self.skip-1)
        if tag in {"p","div","article","section","li","h1","h2"}: self.flush()
    def handle_data(self,data):
        if not self.skip: self.buf.append(data)
def extract(data,ctype,query):
    blocks=[]
    if data.startswith(b"%PDF"):
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        if reader.is_encrypted: raise ValueError("Encrypted PDF")
        for n,page in enumerate(reader.pages[:150],1):
            blocks.extend((f"PDF page {n}"," ".join(s.split())) for s in re.split(r"\n\s*\n",page.extract_text() or ""))
    elif ctype in {"text/html","application/xhtml+xml"}:
        p=Blocks(); p.feed(data.decode(errors="replace")); p.flush()
        blocks=[(f"HTML extraction block {n}",s) for n,s in enumerate(p.blocks,1)]
    elif ctype=="text/plain":
        blocks=[(f"text extraction block {n}",s) for n,s in enumerate(data.decode(errors="replace").split("\n\n"),1)]
    else: raise ValueError("Unsupported media type")
    terms=set(re.findall(r"\w{3,}",query.lower()))
    ranked=sorted(blocks,key=lambda x:len(terms&set(re.findall(r"\w{3,}",x[1].lower()))),reverse=True)
    out=[]
    for loc,s in ranked[:3]:
        if not s.strip(): continue
        m=re.match(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})\.)\s+",s)
        if m: loc+=f"; possible numbered paragraph {m.group(1) or m.group(2)} (review required)"
        out.append({"location":loc,"quote":s[:160]})
    return out
def retrieve(item,query,archive):
    url=item["url"]; domains=item["domains"]; p=up.urlsplit(url)
    try:
        try:
            rb,_=get(f"https://{p.netloc}/robots.txt",domains,limit=500000)
            rp=urllib.robotparser.RobotFileParser(); rp.parse(rb.decode(errors="replace").splitlines())
            if not rp.can_fetch(AGENT,url): raise ValueError("robots.txt disallows retrieval")
        except urllib.error.HTTPError as e:
            if e.code!=404: raise
        data,ctype=get(url,domains)
        item.update(retrieval="retrieved",sha256=hashlib.sha256(data).hexdigest(),retrieved_at=now(),media_type=ctype,excerpts=extract(data,ctype,query))
        if not item["excerpts"]: item["retrieval"]="no_extractable_text"
        if archive and item["tier"]=="official" and data.startswith(b"%PDF"): return data
    except Exception as e: item.update(retrieval="unavailable",error=str(e)[:250],excerpts=[])
    return None
def select(ids):
    if ids==["all"]: return CATALOG
    by={x["id"]:x for x in CATALOG}
    if not ids or any(i not in by for i in ids): raise ValueError("Select catalog IDs, or ['all']")
    return [by[i] for i in dict.fromkeys(ids)]
def package(path):
    output=path.with_suffix(".zip")
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(path.rglob("*")):
            if f.is_file(): z.write(f,f.relative_to(path))
    return str(output)
def locate(dossier_id):
    if not re.fullmatch(r"[a-f0-9]{32}",dossier_id): raise ValueError("Invalid dossier ID")
    p=ROOT/dossier_id
    if not (p/"research.json").is_file(): raise ValueError("Unknown dossier")
    return p
def research(query,resource_ids,limit=3,fetch_limit=15,archive_official_pdfs=False,provider=None):
    if not isinstance(query,str) or not query.strip() or len(query)>500: raise ValueError("Query must be 1–500 characters")
    if not 1<=limit<=10 or not 0<=fetch_limit<=50: raise ValueError("Invalid limits")
    sources=select(resource_ids); provider=provider or BraveSearch()
    groups={}
    for s in sources:
        for d in s["domains"]: groups.setdefault(d,[]).append(s)
    hits={}; coverage=[]
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        jobs={pool.submit(provider.search,query,d,limit):d for d in groups}
        for job in cf.as_completed(jobs):
            d=jobs[job]; g=groups[d]; ids=[s["id"] for s in g]
            try:
                rows=job.result()
                coverage.append({"domain":d,"guide_ids":ids,"status":"completed","hits":len(rows)})
                for r in rows:
                    url=r.get("url","")
                    if not allowed(url,[d]): continue
                    url=canonical(url)
                    item=hits.setdefault(url,{"url":url,"title":html.unescape(r.get("title","")),"snippet":html.unescape(r.get("description",""))[:160],"guide_ids":[],"domains":[],"tier":"official" if all(s["tier"]=="official" for s in g) else "secondary","retrieval":"not_requested","excerpts":[]})
                    item["guide_ids"]=sorted(set(item["guide_ids"]+ids)); item["domains"]=sorted(set(item["domains"]+[d]))
            except Exception as e: coverage.append({"domain":d,"guide_ids":ids,"status":"failed","error":str(e)[:250]})
    items=sorted(hits.values(),key=lambda r:(r["tier"]!="official",r["url"]))
    path=ROOT/uuid.uuid4().hex
    (path/"documents").mkdir(parents=True); (path/"extracts").mkdir()
    for n,item in enumerate(items,1): item["id"]=f"S{n:03d}"
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        jobs={pool.submit(retrieve,i,query,archive_official_pdfs):i for i in items[:fetch_limit]}
        for job in cf.as_completed(jobs):
            i=jobs[job]; data=job.result()
            if data:
                name=f"documents/{i['id']}.pdf"; (path/name).write_bytes(data); i["document"]=name
            if i["excerpts"]: save(path/"extracts"/f"{i['id']}.json",i["excerpts"])
    seen={}
    for i in items:
        digest=i.get("sha256")
        if digest and digest in seen: i["duplicate_of"]=seen[digest]
        elif digest: seen[digest]=i["id"]
    result={"id":path.name,"query":query,"created_at":now(),"coverage":sorted(coverage,key=lambda x:x["domain"]),"sources":items}
    save(path/"research.json",result); save(path/"coverage.json",result["coverage"]); save(path/"resource-catalog.json",sources)
    with (path/"source-index.csv").open("w",encoding="utf-8-sig",newline="") as f:
        keys=["id","title","url","tier","retrieval","retrieved_at","sha256","document","duplicate_of","guide_ids","error"]
        w=csv.DictWriter(f,fieldnames=keys,extrasaction="ignore"); w.writeheader()
        for i in items: w.writerow({k:("’"+str(v) if str(v).startswith(("=","+","-","@")) else v) for k,v in i.items()})
    report=[f"# Research evidence memorandum\n\nQuery: {query}\n\nCreated: {result['created_at']}",
            f"Scopes: {len(groups)}; unique URLs: {len(items)}; failed scopes: {sum(c['status']=='failed' for c in coverage)}.",
            "Evidence collection only. Validate authority, currentness, court hierarchy, legal relevance and pinpoints before relying on it.",
            "## Evidence"]
    for i in items:
        if i.get("duplicate_of"): continue
        report.append(f"### {i['id']} — {i['title']}\n{i['url']}\n\nSource class: {i['tier']}; retrieval: {i['retrieval']}")
        for e in i["excerpts"]: report.append(f"- {e['location']}: {e['quote']}")
        if not i["excerpts"]: report.append("- Discovery lead only; no retrieved text.")
    report.append("## Coverage and gaps\nSee coverage.json and source-index.csv. Failed, blocked, or unindexed sources are not evidence of absence.")
    (path/"research-memorandum.md").write_text("\n\n".join(report),encoding="utf-8")
    result["zip"]=package(path)
    return result
def draft(dossier_id,document_type,findings,review_confirmed=False):
    if not review_confirmed: raise ValueError("Advocate review of validity, relevance and pinpoint citations required")
    if document_type not in {"petition","legal opinion","memorandum"}: raise ValueError("Unsupported document type")
    p=locate(dossier_id); result=json.loads((p/"research.json").read_text(encoding="utf-8"))
    by={i["id"]:i for i in result["sources"]}
    if not findings: raise ValueError("At least one reviewed finding required")
    lines=[f"# {document_type.title()} — reviewed authority brief",f"Dossier: {dossier_id}",
           "Drafting brief only. Verify facts, procedural requirements, relief, and final citations before filing."]
    for f in findings:
        i=by.get(f.get("source_id"))
        if not i or i["retrieval"]!="retrieved": raise ValueError("Source text unavailable")
        quote=f.get("quote",""); loc=f.get("location","")
        if not quote or not any(e["quote"]==quote and e["location"]==loc for e in i["excerpts"]): raise ValueError("Quote and location must exactly match retrieved evidence")
        cite=f.get("reviewed_citation","").strip(); proposition=f.get("proposition","").strip()
        if not cite or not proposition: raise ValueError("Reviewed citation and proposition required")
        lines.append(f"## {proposition}\n\n{cite} [{i['id']}]\n\nSource excerpt ({loc}): {quote}\n\nPublisher: {i['url']}")
    save(p/"reviewed-findings.json",findings)
    (p/"drafting-brief.md").write_text("\n\n".join(lines),encoding="utf-8")
    return {"brief":"\n\n".join(lines),"zip":package(p)}
