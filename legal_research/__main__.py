"""Command line: catalog, research, or draft from reviewed JSON."""
import argparse,json
from pathlib import Path
from . import core
p=argparse.ArgumentParser()
sp=p.add_subparsers(dest="command",required=True)
sp.add_parser("catalog")
r=sp.add_parser("research"); r.add_argument("query"); r.add_argument("--sources",nargs="+",required=True)
r.add_argument("--limit",type=int,default=3); r.add_argument("--fetch-limit",type=int,default=15); r.add_argument("--archive-official-pdfs",action="store_true")
d=sp.add_parser("draft"); d.add_argument("dossier_id"); d.add_argument("document_type",choices=["petition","legal opinion","memorandum"]); d.add_argument("findings",type=Path); d.add_argument("--review-confirmed",action="store_true")
args=p.parse_args()
if args.command=="catalog": value=core.CATALOG
elif args.command=="research": value=core.research(args.query,args.sources,args.limit,args.fetch_limit,args.archive_official_pdfs)
else: value=core.draft(args.dossier_id,args.document_type,json.loads(args.findings.read_text(encoding="utf-8")),args.review_confirmed)
print(json.dumps(value,ensure_ascii=True,indent=2))
