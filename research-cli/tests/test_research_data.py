import unittest,json,tempfile,gzip,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research_data import validate_catalog, verify_batch, numeric, compare_rows, normalize_lookup, safe_response

class ResearchDataTests(unittest.TestCase):
 def catalog(self):return {'status':'complete','total':1,'verified':1,'source':'synthetic fixture','routes':[{'c_code':'123','names':['测试类目']} ]}
 def test_catalog_requires_unique_numeric_codes(self):
  d=self.catalog();self.assertEqual(len(validate_catalog(d)),1)
  d['routes'][0]['c_code']='../x'
  with self.assertRaises(ValueError):validate_catalog(d)
 def test_catalog_rejects_duplicate_and_incomplete(self):
  d=self.catalog();d.update(total=2,verified=2);d['routes']*=2
  with self.assertRaises(ValueError):validate_catalog(d)
  d=self.catalog();d['status']='running'
  with self.assertRaises(ValueError):validate_catalog(d)
 def test_missing_not_zero(self):
  self.assertIsNone(numeric('未取得'));self.assertEqual(numeric('0'),0);self.assertEqual(numeric('1.2万'),12000)
 def test_compare_does_not_invent_new_growth(self):
  r=compare_rows([], [{'商品ID':'1','点击量':'12'}], ['商品ID'], ['点击量'])[0]
  self.assertEqual(r['匹配状态'],'仅本期');self.assertIsNone(r['点击量_变化率'])
 def test_duplicate_and_title_change_not_growth(self):
  a={'商品ID':'1','商品名称':'旧规格','点击量':'2'};b={**a,'商品名称':'新规格','点击量':'4'}
  self.assertEqual(compare_rows([a],[b],['商品ID'],['点击量'])[0]['匹配状态'],'标题或规格变化')
  self.assertIsNone(compare_rows([a,a],[a],['商品ID'],['点击量'])[0]['点击量_差值'])
 def test_zero_baseline_and_missing_current(self):
  a={'id':'1','点击量':'0'};b={'id':'1','点击量':'3'}
  r=compare_rows([a],[b],['id'],['点击量'])[0];self.assertEqual(r['点击量_差值'],3);self.assertIsNone(r['点击量_变化率'])
 def test_lookup_keeps_unverified_totals_unknown(self):
  d={'ok':True,'products':[{'product_id':'123','sales_last_28d':4,'pv_last_28d':10,'metrics_scope_complete':False}]}
  r=normalize_lookup('123',d);self.assertEqual(r['查得近28天销量'],4);self.assertIsNone(r['已核验整链接销量'])
 def test_lookup_never_falls_back_to_another_product_or_bool(self):
  self.assertEqual(normalize_lookup('123',{'ok':True,'products':[{'product_id':'456'}]})['状态'],'未查得')
  d={'ok':True,'products':[{'product_id':'123','sales_last_28d':True,'pv_last_28d':10}]}
  self.assertEqual(normalize_lookup('123',d)['状态'],'指标缺失')
 def test_redaction_recurses(self):
  self.assertEqual(safe_response({'token':'private','data':[{'cookie':'secret','product_id':'123'}]})['data'][0]['cookie'],'[REDACTED]')
 def test_verify_hash_and_unavailable(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);(p/'categories').mkdir();(p/'raw').mkdir();b=gzip.compress(b'{}');(p/'raw/x.gz').write_bytes(b)
   tab={'status':'data_unavailable','rows':[],'pages':[{'path':'raw/x.gz','sha256':hashlib.sha256(b).hexdigest()}]}
   (p/'categories/123.json').write_text(json.dumps({'c_code':'123','products':tab,'keywords':tab}))
   (p/'分类编号目录.json').write_text(json.dumps(self.catalog()))
   (p/'manifest.json').write_text(json.dumps({'status':'complete','results':{'x':{'c_code':'123','file':'categories/123.json'}}}))
   for name in ['商品榜单','关键词搜索量']:(p/(name+'.csv')).write_text('分类编号\n')
   self.assertEqual(verify_batch(p)['categories'],1)
   (p/'raw/x.gz').write_bytes(b'bad')
   with self.assertRaises(ValueError):verify_batch(p)
 def test_subscription_skip_requires_matching_hashed_page_evidence(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);page={'url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123','text':'立即订阅查看详情！'}
   b=gzip.compress(json.dumps(page).encode());(p/'access.gz').write_bytes(b)
   skip={'c_code':'123','reason':'subscription_required','evidence':{'path':'access.gz','sha256':hashlib.sha256(b).hexdigest()}}
   (p/'分类编号目录.json').write_text(json.dumps(self.catalog()))
   (p/'manifest.json').write_text(json.dumps({'status':'complete','results':{},'skipped':{'code:123':skip}}))
   for name in ['商品榜单','关键词搜索量']:(p/(name+'.csv')).write_text('分类编号\n')
   result=verify_batch(p)
   self.assertEqual(result['categories'],0);self.assertEqual(len(result['skipped']),1)
   page['text']='发生了错误';b=gzip.compress(json.dumps(page).encode());(p/'access.gz').write_bytes(b)
   skip['evidence']['sha256']=hashlib.sha256(b).hexdigest()
   (p/'manifest.json').write_text(json.dumps({'status':'complete','results':{},'skipped':{'code:123':skip}}))
   with self.assertRaises(ValueError):verify_batch(p)

if __name__=='__main__':unittest.main()
