"""MCP interface for the legal research toolkit."""
from mcp.server.fastmcp import FastMCP
from . import core

mcp=FastMCP("TLG Legal Research",host="127.0.0.1",port=8765)

@mcp.tool()
def list_sources(region:str="all")->list:
    """List TLG resource guide IDs, candidate domains, source tier and jurisdiction."""
    return [r for r in core.CATALOG if region=="all" or r["region"].lower()==region.lower()]

@mcp.tool()
def run_research(query:str, resource_ids:list[str], limit:int=3, fetch_limit:int=15, archive_official_pdfs:bool=False)->dict:
    """Search selected publisher scopes in parallel, retrieve permitted excerpts, and package dossier. Do not send client secrets. 'all' may consume many paid searches. Enable PDF archive only where authorized."""
    return core.research(query,resource_ids,limit,fetch_limit,archive_official_pdfs)

@mcp.tool()
def reviewed_drafting_brief(dossier_id:str,document_type:str,findings:list[dict],review_confirmed:bool=False)->dict:
    """Only after express human advocate review, create a source-anchored brief. Findings need source_id, exact quote, location, reviewed_citation, and proposition."""
    return core.draft(dossier_id,document_type,findings,review_confirmed)

@mcp.tool()
def dossier_location(dossier_id:str)->str:
    """Return the local ZIP path, not a public download URL."""
    return core.package(core.locate(dossier_id))

if __name__=="__main__":
    import sys
    mcp.run(transport="streamable-http" if "--http" in sys.argv else "stdio")
