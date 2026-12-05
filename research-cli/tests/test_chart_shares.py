import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research_shares import extract_shares
class ShareTests(unittest.TestCase):
 def test_extract(self):
  self.assertEqual(extract_shares('前100名\n搜索曝光量\nSearch\n44.01%\nAd\n55.98%\n点击量\nTop竞争商品'),{'Search':44.01,'Ad':55.98})
 def test_zero(self):
  self.assertEqual(extract_shares('Search 0% Ad 100% Top关键词'),{'Search':0.0,'Ad':100.0})
 def test_bad_or_missing(self):
  for s in ['No Data Search 0% Ad 0%','No Data Search 40% Ad 60%','Search 44%','Search 120% Ad -20%','Search 40% Ad 40%','Top关键词 Search 30% Ad 70%','Search 30% Ad 70% Search 40% Ad 60%']:
   self.assertIsNone(extract_shares(s))
 def test_backfill_audit_analysis_and_idempotence(self):
  import tempfile,json,gzip,hashlib
  from pathlib import Path
  from test_research_pipeline import PipelineTests
  from research_shares import backfill
  from research_audit import audit
  from research_analysis import analyze
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);d=PipelineTests().fixture(p)
   for kind in ('products','keywords'):
    f=p/(kind+'.gz');raw=json.loads(gzip.decompress(f.read_bytes()));raw['url']+='&tab=TOP_20_KEYWORDS';raw['text']='Search 44.01% Ad 55.98% Top关键词\n'+raw['text'];f.write_bytes(gzip.compress(json.dumps(raw).encode()));d[kind]['pages'][0]['sha256']=hashlib.sha256(f.read_bytes()).hexdigest()
   path=p/'categories/123.json';path.write_text(json.dumps(d));before={f.name:f.read_bytes() for f in p.glob('*.gz')}
   self.assertEqual(backfill([p])['extracted'],1)
   saved=path.read_bytes();self.assertEqual(backfill([p])['status'],'verified');self.assertEqual(saved,path.read_bytes())
   self.assertEqual(before,{f.name:f.read_bytes() for f in p.glob('*.gz')})
   analyze([p],p/'analysis',[]);report=json.loads((p/'analysis/分析数据.json').read_text());self.assertEqual(report['categories'][0]['ad_share_pct'],55.98)
   d=json.loads(path.read_text());d['chart_shares']['Ad']=50;path.write_text(json.dumps(d));self.assertIn('chart_shares_evidence',[i['check'] for i in audit([p])['issues']])
 def test_live_snapshot_extracts_shares(self):
  from unittest.mock import patch
  import wing_category_collect as c
  with patch.object(c,'ev',return_value={'text':'Search 20% Ad 80% Top关键词'}):
   self.assertEqual(c.snap()['chart_shares'],{'Search':20.0,'Ad':80.0})
