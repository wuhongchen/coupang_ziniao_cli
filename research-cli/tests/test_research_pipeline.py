import unittest,tempfile,json,gzip,hashlib,csv,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class PipelineTests(unittest.TestCase):
 def test_official_catalog_deduplicates_inline_and_shared_strings(self):
  from research_catalog import import_catalog
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);x=p/'input.xlsx';ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
   with zipfile.ZipFile(x,'w') as z:
    z.writestr('xl/sharedStrings.xml',f'<sst xmlns="{ns}"><si><t>[123] Root&gt;A</t></si></sst>')
    z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><sheetData><row><c r="A5" t="s"><v>0</v></c><c r="B5" t="inlineStr"><is><t>[999] ignored</t></is></c></row><row><c r="A6" t="inlineStr"><is><t>[123] Root&gt;A</t></is></c></row><row><c r="A7" t="inlineStr"><is><t>[456] Root&gt;B</t></is></c></row></sheetData></worksheet>')
   result=import_catalog(x,p/'out',1)
   self.assertEqual(result['categories'],2)
   cat=json.loads((p/'out/catalog.json').read_text());self.assertEqual([r['c_code'] for r in cat['routes']],['123','456'])
   self.assertEqual(len(list((p/'out').glob('part_*.json'))),2)
 def fixture(self,p):
  from research_tables import render_tables
  code='123';url='https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123&preset=LAST_31_1_DAYS'
  metrics=[{'label':'搜索量','value':'1万','change':'10%','direction':'up'},{'label':'点击量','value':'500','change':'5%','direction':'up'}]
  row={'kind':'keyword','rank':'1','title':'word','url':None,'image':None,'info':'','metrics':metrics,'raw_cells':[]}
  tab={'status':'complete','rows':[{**row,'page':1}],'pages':[]}
  doc={'c_code':code,'url':url,'breadcrumb':['测试','床品'],'preset':'LAST_31_1_DAYS','observed_at':'2026-01-01T12:00:00+08:00','summary':[]}
  for k in ['products','keywords']:
   rows=[] if k=='products' else [row];page={'url':url,'breadcrumb':doc['breadcrumb'],'rows':rows,'summary':[],'text':'尚無可用資料' if not rows else 'word','grid_html':'<div class="_container_1a03u_1"><span>1</span></div>' if rows else ''}
   raw=gzip.compress(json.dumps(page).encode());(p/(k+'.gz')).write_bytes(raw)
   doc[k]={'status':'complete' if rows else 'data_unavailable','rows':[{**r,'page':1} for r in rows],'pages':[{'path':k+'.gz','sha256':hashlib.sha256(raw).hexdigest()}]}
  (p/'categories').mkdir();(p/'categories/123.json').write_text(json.dumps(doc))
  entry={'c_code':code,'file':'categories/123.json','names':doc['breadcrumb'],'products':0,'keywords':1,'product_status':'data_unavailable','keyword_status':'complete'}
  m={'status':'complete','store_id':'synthetic','root_category':'测试','preset':'LAST_31_1_DAYS','results':{'code:123':entry},'failures':{},'dataset_issues':{}}
  (p/'manifest.json').write_text(json.dumps(m));(p/'分类编号目录.json').write_text(json.dumps({'status':'complete','total':1,'verified':1,'routes':[{'c_code':code}]}))
  tables=render_tables(p,m)
  for name,rows in tables.items():
   with (p/(name+'.csv')).open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
  return doc
 def test_audit_checks_values_not_only_counts(self):
  from research_audit import audit
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);self.fixture(p)
   self.assertEqual(audit([p])['status'],'verified')
   f=p/'关键词搜索量.csv';f.write_text(f.read_text().replace('500','501'))
   result=audit([p]);self.assertEqual(result['status'],'failed');self.assertIn('csv_values',[i['check'] for i in result['issues']])
 def test_audit_rejects_duplicate_batches(self):
  from research_audit import audit
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);self.fixture(p)
   self.assertEqual(audit([p,p])['status'],'failed')
 def test_analyze_preserves_missing_growth_and_deduplicates(self):
  from research_analysis import deduplicate,growth
  self.assertIsNone(growth([{'label':'搜索量','change':'100%','direction':None}],'搜索量'))
  a={'word':'a b','clicks':10,'search':100};b={**a,'clicks':20};c={**a,'word':'ab'}
  rows=deduplicate([a,b,c]);self.assertEqual(len(rows),2);self.assertEqual(next(r for r in rows if r['word']=='a b')['search'],100)
 def test_analyze_end_to_end_and_rejects_corruption(self):
  from research_analysis import analyze
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'batch';p.mkdir();self.fixture(p)
   result=analyze([p],Path(t)/'analysis',[],1,1,0)
   self.assertEqual(result['status'],'complete');self.assertTrue((Path(t)/'analysis/分析报告.md').exists())
   (p/'keywords.gz').write_bytes(b'bad')
   with self.assertRaises(ValueError):analyze([p],Path(t)/'bad',[],1,1,0)

 def test_audit_rejects_raw_metric_mismatch_even_with_valid_hash(self):
  from research_audit import audit
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);self.fixture(p);doc=json.loads((p/'categories/123.json').read_text());page=json.loads(gzip.decompress((p/'keywords.gz').read_bytes()))
   page['rows'][0]['metrics'][1]['value']='501';raw=gzip.compress(json.dumps(page).encode());(p/'keywords.gz').write_bytes(raw)
   doc['keywords']['pages'][0]['sha256']=hashlib.sha256(raw).hexdigest();(p/'categories/123.json').write_text(json.dumps(doc))
   self.assertIn('raw_rows_mismatch',[i['check'] for i in audit([p])['issues']])
 def test_audit_checks_summary_against_raw_evidence(self):
  from research_audit import audit
  from research_tables import render_tables
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);self.fixture(p);path=p/'categories/123.json';doc=json.loads(path.read_text());doc['summary']=[{'label':'点击量','value':'99','change':'','direction':None}];path.write_text(json.dumps(doc))
   m=json.loads((p/'manifest.json').read_text());rows=render_tables(p,m)['分类概览']
   with (p/'分类概览.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
   self.assertIn('summary_evidence',[i['check'] for i in audit([p])['issues']])
 def test_audit_rejects_extra_csv_metric(self):
  from research_audit import audit
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);self.fixture(p);f=p/'关键词搜索量.csv'
   with f.open() as stream:rows=list(csv.DictReader(stream))
   rows[0]['平均价格']='999999'
   with f.open('w') as stream:
    w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
   self.assertEqual(audit([p])['status'],'failed')
