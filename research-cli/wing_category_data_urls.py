from wing_category_collect import *
from wing_category_tables import export as export_tables
import csv,subprocess

def retryable_error(exc):
 return isinstance(exc,(TimeoutError,subprocess.TimeoutExpired)) or any(t in str(exc).lower() for t in ('超时','timeout','timed out','target_not_found','cdp_error','发生了错误'))


def save_catalog(catalog):
 write('分类编号目录.json',catalog);p=OUT/'分类编号目录.csv';tmp=p.with_suffix('.csv.tmp')
 fields=['Wing_c_code','后台displayCategoryCode','韩文完整分类','已核验页面分类名称','页面位置索引','核验方式','来源URL']
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in catalog['routes']:w.writerow(dict(zip(fields,[r['c_code'],r['c_code'],' > '.join(r.get('names_ko',[])),' > '.join(r['names_zh']) if r.get('names_zh') else '', '.'.join(map(str,r['indices'])) if r.get('indices') else '',r.get('verification_method','page_url'),r['url']])))
 tmp.replace(p)
def publish_phase(m,total):
 write('manifest.json',m);export_tables();write('two_phase_run.json',{'phase':'page_data','status':m['status'],'verified_codes':total,'total_leaf_routes':total,'saved_datasets':len(m['results']),'dataset_issues':m.get('dataset_issues',{}),'failures':m.get('failures',{}),'updated_at':now()})
def load_category(url,code):
 # Wing can transiently render its subscription landing screen while loading.
 # Confirm it with one fresh read-only navigation before classifying a skip.
 for attempt in range(2):
  browser.call('navigate',{'url':url})
  try:
   return wait(lambda:(a if a['breadcrumb'] and a['breadcrumb'][0]==ROOT_CATEGORY and parse_qs(urlsplit(a['url']).query).get('c_code')==[code] else None) if (a:=snap()) else None,25)
  except RuntimeError as exc:
   if attempt==0 and str(exc).startswith('SUBSCRIPTION_REQUIRED:'):time.sleep(3);continue
   if retryable_error(exc):
    page=snap()
    if urlsplit(page['url']).hostname!='wing.coupang.com':raise RuntimeError('登录失效或页面模块变化，停止采集') from exc
    if PROFILE['expected_title'] not in page.get('title',''):raise RuntimeError('登录店铺身份不符') from exc
   raise
def run_urls(limit=None,retry_unavailable=False,codes=None):
 catalog=read('分类编号目录.json');routes=catalog['routes']
 selected=set(codes or [])
 if selected-{r['c_code'] for r in routes}:raise ValueError('指定分类编号不在当前目录')
 if m0:=read('manifest.json'):
  if m0.get('status')=='complete' and not retry_unavailable:return
 if catalog['status']!='complete' or catalog['verified']!=catalog['total'] or len(routes)!=catalog['total']:raise RuntimeError('分类编号尚未全部核验，不能进入数据阶段')
 for route in routes:
  route.setdefault('url','https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code='+route['c_code']+'&preset=LAST_31_1_DAYS')
  route.setdefault('names',route.get('names_zh') or route.get('names_ko') or [])
 ui_routes=read('taxonomy_v2.json',{'leaves':[]})['leaves'];new_count=0
 m=read('manifest.json');scope={'codes':sorted(selected),'retry_unavailable':retry_unavailable}
 start=m.pop('next_route_index',0) if m.get('status')=='ready_to_continue' and m.get('resume_scope',{'codes':[],'retry_unavailable':False})==scope else 0
 m['resume_scope']=scope;m['total_routes']=len(routes);m['status']='running';publish_phase(m,len(routes))
 for route_index in range(start,len(routes)):
  route=routes[route_index]
  code=route['c_code']
  if selected and code not in selected:continue
  key='.'.join(map(str,route['indices'])) if route.get('indices') else 'code:'+code;path=f'categories/{code}.json'
  existing_key=next((k for k,e in m['results'].items() if e['c_code']==code),None)
  if existing_key:key=existing_key
  old=read(path)
  if key in m.get('skipped',{}):continue
  refresh_empty=retry_unavailable and old and any(old.get(f,{}).get('status')=='data_unavailable' for f in ('products','keywords'))
  if not refresh_empty and key in m['results'] and key not in m.get('dataset_issues',{}) and key not in m.get('failures',{}):continue
  data=old
  for attempt in range(3):
   try:
    url='https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code='+code+'&preset=LAST_31_1_DAYS'
    r=load_category(url,code)
    if PROFILE['expected_title'] not in r['title']:raise RuntimeError('登录店铺身份不符')
    route['names_zh']=r['breadcrumb'];route['names']=r['breadcrumb'];candidates=[u for u in ui_routes if u['names']==r['breadcrumb']]
    if len(candidates)==1:
     route['indices']=candidates[0]['indices'];key='.'.join(map(str,route['indices']))
    route['verification_method']='official_excel_and_wing_url';catalog['page_verified']=sum(x.get('verification_method')=='official_excel_and_wing_url' for x in routes);save_catalog(catalog)
    if data is None:data={'c_code':code,'url':url,'breadcrumb':route['names'],'preset':'LAST_31_1_DAYS','summary':r['summary'],'observed_at':now()}
    for name,kind,field in [('Top竞争商品','product','products'),('Top关键词','keyword','keywords')]:
     if field not in data or data[field]['status']=='page_error' or (retry_unavailable and data[field]['status']=='data_unavailable'):
      data[field]=collect_tab(code,name,kind);data[field]['observed_at']=now()
      for ref in data[field]['pages']:ref.setdefault('archived_at',data[field]['observed_at'])
      # Persist each completed tab before attempting the next one.
      write(path,data)
      if data[field]['status']=='page_error':
       write('diagnostics/page_errors/'+code+'_'+str(attempt+1)+'.json',data[field]);raise RuntimeError('Wing页面发生了错误')
     else:
      for ref in data[field]['pages']:ref.setdefault('archived_at',data[field].get('observed_at',data.get('observed_at',now())))
    rfinal=snap();data['summary']=rfinal['summary'];data['chart_shares']=rfinal.get('chart_shares');data.pop('chart_shares_source',None);data['observed_at']=now();write(path,data)
    m['results'][key]={**route,'url':url,'file':path,'products':len(data['products']['rows']),'keywords':len(data['keywords']['rows']),'product_status':data['products']['status'],'keyword_status':data['keywords']['status']}
    m['failures'].pop(key,None)
    for failed_key,detail in list(m['failures'].items()):
     if detail.get('route',{}).get('c_code')==code:
      write('diagnostics/recovered_failures/'+code+'_'+datetime.now().strftime('%H%M%S')+'.json',detail);m['failures'].pop(failed_key)
    if any(data[x]['status']=='page_error' for x in ('products','keywords')):m.setdefault('dataset_issues',{})[key]={'c_code':code,'products':data['products']['status'],'keywords':data['keywords']['status'],'reason':'Wing页面发生了错误，已单列保留原始证据'}
    else:m.setdefault('dataset_issues',{}).pop(key,None)
    m['updated_at']=now();publish_phase(m,len(routes));print(f'URL_DATA {len(m["results"])}/{len(routes)} code={code}',flush=True)
    memory=ev('''({heap_used:performance.memory?.usedJSHeapSize||null,heap_limit:performance.memory?.jsHeapSizeLimit||null})''');write('diagnostics/latest_data_memory.json',{'at':now(),'code':code,**memory})
    if memory.get('heap_used') and memory['heap_used']>1500000000:raise RuntimeError('JS内存超1.5GB安全阈值，主动停止')
    time.sleep(3);new_count+=1
    if limit and new_count>=limit and route_index+1<len(routes):
     m['next_route_index']=route_index+1;m['status']='ready_to_continue';publish_phase(m,len(routes));return
    break
   except Exception as e:
    if str(e).startswith('SUBSCRIPTION_REQUIRED:'):
     access=ev(JS)
     if PROFILE['expected_title'] not in access['title'] or access.get('breadcrumb') or access.get('rows') or parse_qs(urlsplit(access['url']).query).get('c_code')!=[code] or not any(t in access.get('text','') for t in ('立即订阅查看详情','지금 구독하고 확인')):raise RuntimeError('订阅限制页面身份未核实，停止')
     evidence=save_raw(code,'access',1,access)
     if key not in m['results']:m.setdefault('skipped',{})[key]={**route,'reason':'subscription_required','evidence':evidence,'observed_at':now()}
     else:write('diagnostics/access_changed/'+code+'.json',{'reason':'subscription_required','evidence':evidence})
     m['failures'].pop(key,None);publish_phase(m,len(routes));print(f'SKIP_SUBSCRIPTION code={code}',flush=True)
     new_count+=1
     if limit and new_count>=limit and route_index+1<len(routes):
      m['next_route_index']=route_index+1;m['status']='ready_to_continue';publish_phase(m,len(routes));return
     break
    recoverable=retryable_error(e)
    detail={'route':route,'error':str(e),'at':now(),'attempts':attempt+1}
    write('diagnostics/retries/'+code+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json',detail)
    if recoverable and attempt<2:
     delay=3*(attempt+1)
     print(f'RETRY code={code} attempt={attempt+1}/3 wait={delay}s error={e}',flush=True)
     time.sleep(delay);continue
    m['failures'][key]=detail
    if not recoverable:
     m['status']='interrupted';publish_phase(m,len(routes));raise
    print(f'FAILED_CONTINUE code={code} attempts=3 error={e}',flush=True)
    new_count+=1;publish_phase(m,len(routes))
    if limit and new_count>=limit and route_index+1<len(routes):
     m['next_route_index']=route_index+1;m['status']='ready_to_continue';publish_phase(m,len(routes));return
    break
 m.pop('next_route_index',None)
 if m['failures']:
  m['status']='partial';publish_phase(m,len(routes));return
 if {e['c_code'] for e in m['results'].values()}|{e['c_code'] for e in m.get('skipped',{}).values()}!={r['c_code'] for r in routes}:
  m['status']='partial';publish_phase(m,len(routes));return
 m['status']='complete_with_issues' if m.get('dataset_issues') else 'complete';m['completed_at']=now();publish_phase(m,len(routes))
