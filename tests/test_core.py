import json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from legal_research import core

class Search:
    def search(self,query,domain,count):
        if domain=="sci.gov.in": raise RuntimeError("offline test failure")
        return [{"url":f"https://{domain}/case?utm_source=x","title":"Fixture authority"},
                {"url":f"https://{domain}/case","title":"Duplicate"}]
def retrieved(item,query,archive):
    item.update(retrieval="retrieved",sha256="abc",retrieved_at="fixture",excerpts=[{"location":"PDF page 4","quote":"Fixture text supplied for testing only."}])
    return b"%PDF-fixture" if archive else None

class Tests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(core.CATALOG),106)
        self.assertEqual(len({x["id"] for x in core.CATALOG}),106)
        self.assertTrue(all(x["domains"] for x in core.CATALOG))
        self.assertEqual(core.select(["all"]),core.CATALOG)
    def test_domain_check(self):
        self.assertTrue(core.allowed("https://www.sci.gov.in/a",["sci.gov.in"]))
        self.assertFalse(core.allowed("https://sci.gov.in.bad.example/a",["sci.gov.in"]))
        self.assertFalse(core.allowed("http://sci.gov.in/a",["sci.gov.in"]))
        self.assertFalse(core.allowed("https://bad.example@sci.gov.in/a",["sci.gov.in"]))
        self.assertEqual(core.canonical("https://sci.gov.in/a?utm_source=x#foo"),"https://sci.gov.in/a")
    def test_extract(self):
        evidence=core.extract(b"<p>[12] This fixture discusses contractual obligations and provides a useful example.</p>","text/html","contractual obligations")
        self.assertIn("possible numbered paragraph 12",evidence[0]["location"])
    def test_dossier_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(core,"ROOT",Path(tmp)),patch.object(core,"retrieve",side_effect=retrieved):
            result=core.research("contract",["tlg-001","tlg-002","tlg-003"],provider=Search(),archive_official_pdfs=True)
            self.assertEqual(len(result["sources"]),2)
            self.assertEqual(sum(x["status"]=="failed" for x in result["coverage"]),1)
            self.assertTrue(any("duplicate_of" in x for x in result["sources"]))
            with zipfile.ZipFile(result["zip"]) as z:
                self.assertIn("research-memorandum.md",z.namelist())
                self.assertIn("source-index.csv",z.namelist())
                self.assertIn("documents/S001.pdf",z.namelist())
            f={"source_id":"S001","location":"PDF page 4","quote":"Fixture text supplied for testing only.","reviewed_citation":"Fixture citation","proposition":"Fixture proposition"}
            with self.assertRaises(ValueError): core.draft(result["id"],"memorandum",[f])
            with self.assertRaises(ValueError): core.draft(result["id"],"memorandum",[{**f,"quote":"Fabricated"}],True)
            draft=core.draft(result["id"],"memorandum",[f],True)
            self.assertIn("Fixture citation",draft["brief"])
            with zipfile.ZipFile(draft["zip"]) as z: self.assertIn("drafting-brief.md",z.namelist())
    def test_invalid_dossier(self):
        with self.assertRaises(ValueError): core.locate("../escape")
