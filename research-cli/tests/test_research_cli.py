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
    # A memory stop can occur after the category file was saved. Resuming must
    # revisit that category and clear its failure, not skip it forever.
    manifest=json.loads((p/'manifest.json').read_text())
    manifest.update(status='interrupted',failures={'code:123':{'route':catalog['routes'][0],'error':'JS内存超1.5GB安全阈值，主动停止'}})
    research.write(p/'manifest.json',manifest)
    collector.run_urls()
    self.assertGreater(call.call_count,count)
    self.assertEqual(research.verify_batch(p)['categories'],1)
    research.write(p/'manifest.json',{**manifest,'status':'ready','results':{},'failures':{}})
    with patch.object(collector,'snap',side_effect=[RuntimeError('SUBSCRIPTION_REQUIRED: 商业洞察订阅权限不可用'),snap,snap]):
     collector.run_urls()
    self.assertEqual(research.verify_batch(p)['categories'],1)
    research.write(p/'manifest.json',{**manifest,'status':'ready','results':{},'failures':{}})
    access={**snap,'breadcrumb':[],'rows':[],'text':'立即订阅查看详情！'}
    with patch.object(collector,'snap',side_effect=RuntimeError('SUBSCRIPTION_REQUIRED: 商业洞察订阅权限不可用')),patch.object(collector,'ev',return_value=access),patch.object(collector,'collect_tab') as tabs:
     collector.run_urls();tabs.assert_not_called()
    checked=research.verify_batch(p)
    self.assertEqual(checked['categories'],0);self.assertEqual(len(checked['skipped']),1)
 def test_login_redirect_is_not_retried_as_timeout(self):
  import wing_category_data_urls as c
  with patch.object(c.browser,'call'),patch.object(c,'wait',side_effect=RuntimeError('页面等待超时')),patch.object(c,'snap',return_value={'url':'https://xauth.coupang.com/login','title':'登录'}):
   with self.assertRaisesRegex(RuntimeError,'登录失效'):c.load_category('https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123','123')
 def test_retry_classifier_preserves_identity_and_interrupts(self):
  import wing_category_data_urls as c
  self.assertFalse(c.retryable_error(RuntimeError('登录店铺身份不符')))
  self.assertFalse(c.retryable_error(RuntimeError('JS内存超1.5GB安全阈值，主动停止')))
  self.assertTrue(c.retryable_error(RuntimeError('TARGET_NOT_FOUND')))
 def retry_scenario(self, fail_count, limit=None, failure_stage='load'):
  from contextlib import ExitStack
  with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
   p=Path(tmp)
   import wing_category_runtime as rt
   rt.configure(p,p,{'browser_id':'1','store_id':'ziniao:1','expected_title':'Test Store'},'test-target','测试')
   import wing_category_data_urls as c
   stack.enter_context(patch.object(c,'PROFILE',rt.PROFILE))
   stack.enter_context(patch.object(c,'OUT',p))
   stack.enter_context(patch.object(c,'ROOT_CATEGORY','测试'))
   stack.enter_context(patch.object(c,'export_tables'))
   routes=[{'c_code':code,'names':['测试',code]} for code in ['123','456']]
   research.write(p/'分类编号目录.json',{'status':'complete','total':2,'verified':2,'routes':routes})
   research.bind_manifest(p,{'store_id':'ziniao:1'},'测试','LAST_31_1_DAYS',routes)
   calls=[];attempts=[0];current=['123'];product_calls=[]
   def load(url,code):
    current[0]=code;calls.append(code)
    if code=='123' and failure_stage=='load':
     attempts[0]+=1
     if attempts[0]<=fail_count:raise RuntimeError('页面等待超时，不猜测或填零')
    return {'breadcrumb':['测试',code],'url':url,'title':'Wing Test Store','summary':[]}
   def tab(code,*args):
    if args[-1]=='product':product_calls.append(code)
    if code=='123' and (failure_stage in ('tab','page_error') or (failure_stage=='second_tab' and args[-1]=='keyword')):
     attempts[0]+=1
     if attempts[0]<=fail_count:
      if failure_stage=='page_error':return {'status':'page_error','rows':[],'pages':[]}
      raise RuntimeError('页面等待超时，不猜测或填零')
    return {'status':'complete','rows':[],'pages':[]}
   for name,value in [('load_category',load),('collect_tab',tab)]:stack.enter_context(patch.object(c,name,side_effect=value))
   stack.enter_context(patch.object(c,'snap',return_value={'summary':[]}))
   stack.enter_context(patch.object(c,'ev',return_value={}))
   stack.enter_context(patch.object(c.time,'sleep'))
   c.run_urls(limit)
   if limit:c.run_urls(limit)
   m=json.loads((p/'manifest.json').read_text())
   self.assertIn('code:456',m['results'])
   if fail_count>=3:
    self.assertEqual(m['status'],'partial');self.assertIn('code:123',m['failures'])
    self.assertNotIn('code:123',m.get('skipped',{}));self.assertEqual(calls.count('123'),3)
    self.assertEqual(m['failures']['code:123']['attempts'],3)
    # A new invocation retries failed categories and preserves successful ones.
    attempts[0]=fail_count;c.run_urls()
    self.assertEqual(json.loads((p/'manifest.json').read_text())['status'],'complete')
    self.assertEqual(calls.count('456'),1)
    if failure_stage=='second_tab':self.assertEqual(product_calls.count('123'),1)
   else:
    self.assertEqual(m['status'],'complete');self.assertFalse(m['failures'])
    self.assertEqual(calls.count('123'),fail_count+1)
 def test_timeout_retries_then_recovers(self):self.retry_scenario(1)
 def test_tab_timeout_retries_entire_category(self):self.retry_scenario(1,failure_stage='tab')
 def test_exhausted_timeout_records_and_continues(self):self.retry_scenario(3)
 def test_successful_product_survives_keyword_failure_and_resume(self):self.retry_scenario(3,failure_stage='second_tab')
 def test_page_error_retries_and_continues(self):self.retry_scenario(3,failure_stage='page_error')
 def test_limit_advances_past_failed_category(self):self.retry_scenario(3,limit=1)
 def test_unavailable_retry_preserves_successful_tab_timestamp(self):
  from contextlib import ExitStack
  with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
   p=Path(tmp)
   import wing_category_runtime as rt
   rt.configure(p,p,{'browser_id':'1','store_id':'ziniao:1','expected_title':'Test Store'},'target','测试')
   import wing_category_data_urls as c
   for name,v in [('PROFILE',rt.PROFILE),('OUT',p),('ROOT_CATEGORY','测试')]:stack.enter_context(patch.object(c,name,v))
   stack.enter_context(patch.object(c,'export_tables'))
   route={'c_code':'123','names':['测试','子类']};catalog={'status':'complete','total':1,'verified':1,'routes':[route]}
   research.write(p/'分类编号目录.json',catalog);research.bind_manifest(p,{'store_id':'ziniao:1'},'测试','LAST_31_1_DAYS',catalog['routes'])
   doc={'c_code':'123','url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123','breadcrumb':route['names'],'summary':[],'observed_at':'old','products':{'status':'complete','rows':[],'pages':[{'path':'old.gz'}]},'keywords':{'status':'data_unavailable','rows':[],'pages':[]}}
   research.write(p/'categories/123.json',doc);m=json.loads((p/'manifest.json').read_text());m.update(status='complete',results={'code:123':{**route,'file':'categories/123.json','products':0,'keywords':0}});research.write(p/'manifest.json',m)
   stack.enter_context(patch.object(c,'load_category',return_value={'title':'Test Store','breadcrumb':route['names'],'summary':[]}))
   stack.enter_context(patch.object(c,'snap',return_value={'summary':[]}));stack.enter_context(patch.object(c,'ev',return_value={}));stack.enter_context(patch.object(c.time,'sleep'))
   call=stack.enter_context(patch.object(c,'collect_tab',return_value={'status':'complete','rows':[{'title':'new'}],'pages':[]}))
   c.run_urls(retry_unavailable=True,codes=['123'])
   result=json.loads((p/'categories/123.json').read_text());self.assertEqual(result['products']['pages'][0]['archived_at'],'old');self.assertEqual(len(result['keywords']['rows']),1);self.assertEqual(call.call_count,1)
 def test_collect_can_resume_from_subscription_detail_but_doctor_cannot(self):
  info={'url':'https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code=123','title':'Wing Test Store','text':'立即订阅查看详情','visible':'visible'}
  research.check_page(info,{'expected_title':'Test Store'},allow_subscription=True)
  with self.assertRaises(RuntimeError):research.check_page(info,{'expected_title':'Test Store'})
  with self.assertRaises(RuntimeError):research.check_page({**info,'title':'Other'}, {'expected_title':'Test Store'},allow_subscription=True)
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
