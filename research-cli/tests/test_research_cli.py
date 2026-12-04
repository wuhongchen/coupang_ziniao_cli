import unittest,sys,json,tempfile,os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import research

class ResearchCliTests(unittest.TestCase):
 def test_collect_minimal_catalog_without_taxonomy_and_resume(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)
   import wing_category_runtime as rt
   rt.configure(p,p,{'browser_id':'1','store_id':'ziniao:1','expected_title':'Test Store'},'test-target','测试')
   import wing_category_data_urls as collector
   catalog={'status':'complete','total':1,'verified':1,'routes':[{'c_code':'123','names':['测试','子类']}]}
   research.write(p/'分类编号目录.json',catalog);research.bind_manifest(p,{'store_id':'ziniao:1'},'测试','LAST_31_1_DAYS',catalog['routes'])
   snap={'breadcrumb':['测试','子类'],'url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123','title':'Wing Test Store','summary':[]}
   import gzip,hashlib
   b=gzip.compress(b'{}');(p/'sample.gz').write_bytes(b)
   tab={'status':'data_unavailable','rows':[],'pages':[{'path':'sample.gz','sha256':hashlib.sha256(b).hexdigest()}]}
   with patch.object(collector.browser,'call') as call,patch.object(collector,'snap',return_value=snap),patch.object(collector,'collect_tab',return_value=tab),patch.object(collector,'ev',return_value={}),patch.object(collector.time,'sleep'):
    collector.run_urls();self.assertEqual(research.verify_batch(p)['categories'],1)
    count=call.call_count;collector.run_urls();self.assertEqual(call.call_count,count)
 def test_scope_cannot_rebind_checkpoint(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);profile={'store_id':'ziniao:1'};routes=[{'c_code':'123'}]
   research.bind_manifest(p,profile,'测试','LAST_31_1_DAYS',routes)
   with self.assertRaises(ValueError):research.bind_manifest(p,{'store_id':'ziniao:2'},'测试','LAST_31_1_DAYS',routes)
   with self.assertRaises(ValueError):research.bind_manifest(p,profile,'测试','LAST_31_1_DAYS',[{'c_code':'456'}])
 def test_preflight_requires_visible_identity_and_subscription(self):
  info={'url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail','title':'Wing Test Store','text':'','visible':'visible'}
  research.check_page(info,{'expected_title':'Test Store'})
  for changes in [{'visible':'hidden'},{'title':'different'},{'text':'立即订阅查看详情'},{'url':'https://xauth.coupang.com/login'}]:
   with self.assertRaises(RuntimeError):research.check_page({**info,**changes},{'expected_title':'Test Store'})
 def test_lookup_partial_then_resume_without_repeating_success(self):
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'FAKE_LOOKUP_KEY':'synthetic-secret'}),patch('research.time.sleep'):
   p=Path(tmp);ids=p/'ids.txt';ids.write_text('123\n456\n');args=SimpleNamespace(ids_file=ids,lookup_url='https://example.invalid/api/product-lookup',key_env='FAKE_LOOKUP_KEY',destination=p/'data')
   def response(pid):
    r=MagicMock();r.status=200;r.read.return_value=json.dumps({'ok':True,'token':'synthetic-secret','products':[{'product_id':pid,'sales_last_28d':0,'pv_last_28d':4,'metrics_scope_complete':False}]}).encode();r.__enter__.return_value=r;return r
   with patch('research.urllib.request.urlopen',side_effect=[response('123'),TimeoutError()]):self.assertEqual(research.lookup(args)['status'],'partial')
   with patch('research.urllib.request.urlopen',return_value=response('456')) as call:
    self.assertEqual(research.lookup(args)['success'],2);self.assertEqual(call.call_count,1)
   self.assertNotIn('synthetic-secret',''.join(f.read_text() for f in args.destination.rglob('*.json')))
   self.assertTrue(list((args.destination/'raw').glob('456_*.json')))

if __name__=='__main__':unittest.main()
