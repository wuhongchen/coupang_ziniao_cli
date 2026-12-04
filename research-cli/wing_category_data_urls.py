from wing_category_collect import *
from wing_category_tables import export as export_tables
import csv

def save_catalog(catalog):
 write('分类编号目录.json',catalog);p=OUT/'分类编号目录.csv';tmp=p.with_suffix('.csv.tmp')
 fields=['Wing_c_code','后台displayCategoryCode','韩文完整分类','已核验页面分类名称','页面位置索引','核验方式','来源URL']
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in catalog['routes']:w.writerow(dict(zip(fields,[r['c_code'],r['c_code'],' > '.join(r.get('names_ko',[])),' > '.join(r['names_zh']) if r.get('names_zh') else '', '.'.join(map(str,r['indices'])) if r.get('indices') else '',r.get('verification_method','page_url'),r['url']])))
 tmp.replace(p)
def publish_phase(m,total):
 write('manifest.json',m);export_tables();write('two_phase_run.json',{'phase':'page_data','status':m['status'],'verified_codes':total,'total_leaf_routes':total,'saved_datasets':len(m['results']),'dataset_issues':m.get('dataset_issues',{}),'failures':m.get('failures',{}),'updated_at':now()})
def run_urls(limit=None):
 catalog=read('分类编号目录.json');routes=catalog['routes']
 if m0:=read('manifest.json'):
  if m0.get('status')=='complete':return
 if catalog['status']!='complete' or catalog['verified']!=catalog['total'] or len(routes)!=catalog['total']:raise RuntimeError('分类编号尚未全部核验，不能进入数据阶段')
 for route in routes:
  route.setdefault('url','https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code='+route['c_code']+'&preset=LAST_31_1_DAYS')
  route.setdefault('names',route.get('names_zh') or route.get('names_ko') or [])
 ui_routes=read('taxonomy_v2.json',{'leaves':[]})['leaves'];new_count=0
 m=read('manifest.json');m['total_routes']=len(routes);m['status']='running';publish_phase(m,len(routes))
 for route in routes:
  code=route['c_code'];key='.'.join(map(str,route['indices'])) if route.get('indices') else 'code:'+code;path=f'categories/{code}.json'
  existing_key=next((k for k,e in m['results'].items() if e['c_code']==code),None)
  if existing_key:key=existing_key
  old=read(path)
  if key in m['results'] and key not in m.get('dataset_issues',{}):continue
  try:
   url='https://wing.coupang.com/tenants/business-insight/category-analysis/detail?c_code='+code+'&preset=LAST_31_1_DAYS'
   browser.call('navigate',{'url':url})
   r=wait(lambda:(a if a['breadcrumb'] and a['breadcrumb'][0] in (ROOT_CATEGORY,) and parse_qs(urlsplit(a['url']).query).get('c_code')==[code] else None) if (a:=snap()) else None,25)
   if PROFILE['expected_title'] not in r['title']:raise RuntimeError('登录店铺身份不符')
   route['names_zh']=r['breadcrumb'];route['names']=r['breadcrumb'];candidates=[u for u in ui_routes if u['names']==r['breadcrumb']]
   if len(candidates)==1:
    route['indices']=candidates[0]['indices'];key='.'.join(map(str,route['indices']))
   route['verification_method']='official_excel_and_wing_url';catalog['page_verified']=sum(x.get('verification_method')=='official_excel_and_wing_url' for x in routes);save_catalog(catalog)
   data=old or {'c_code':code,'url':url,'breadcrumb':route['names'],'preset':'LAST_31_1_DAYS','summary':r['summary']}
   for name,kind,field in [('Top竞争商品','product','products'),('Top关键词','keyword','keywords')]:
    if field not in data or data[field]['status']=='page_error':data[field]=collect_tab(code,name,kind)
   rfinal=snap();data['summary']=rfinal['summary'];data['observed_at']=now();write(path,data)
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
   if limit and new_count>=limit:
    m['status']='ready_to_continue';publish_phase(m,len(routes));return
  except Exception as e:
   m['status']='interrupted';m['failures'][key]={'route':route,'error':str(e),'at':now()};publish_phase(m,len(routes));raise
 if len({e['c_code'] for e in m['results'].values()})!=len(routes) or m['failures']:raise RuntimeError('分类覆盖或未解决故障未通过终验，不能标为完成')
 m['status']='complete_with_issues' if m.get('dataset_issues') else 'complete';m['completed_at']=now();publish_phase(m,len(routes))
