"""Offline validation and comparisons; no credentials or store defaults."""
from pathlib import Path
from collections import defaultdict
import csv,gzip,hashlib,json,math,re
from urllib.parse import urlsplit,parse_qs

def validate_catalog(data):
 routes=data.get('routes',[])
 if data.get('status')!='complete' or not routes or data.get('total')!=len(routes) or data.get('verified')!=len(routes):raise ValueError('分类目录不完整')
 codes=[r.get('c_code') for r in routes]
 if any(not isinstance(c,str) or not re.fullmatch(r'[0-9]+',c) for c in codes) or len(set(codes))!=len(codes):raise ValueError('分类编号须为唯一数字字符串')
 return routes

def inside(root,name):
 p=(Path(root)/name).resolve()
 if not p.is_relative_to(Path(root).resolve()):raise ValueError('归档路径越界')
 return p

def verify_batch(root):
 root=Path(root);m=json.loads((root/'manifest.json').read_text());routes=validate_catalog(json.loads((root/'分类编号目录.json').read_text()))
 entries=list(m.get('results',{}).values());expected={r['c_code'] for r in routes}
 skipped=list(m.get('skipped',{}).values());saved_codes={r['c_code'] for r in entries};skipped_codes={r['c_code'] for r in skipped}
 if m.get('status')!='complete' or m.get('failures') or m.get('dataset_issues') or len(entries)!=len(saved_codes) or len(skipped)!=len(skipped_codes) or saved_codes & skipped_codes or saved_codes|skipped_codes!=expected:raise ValueError('批次未完整完成，不能发布完整结果')
 for e in skipped:
  raw=e.get('evidence',{});b=inside(root,raw.get('path','')).read_bytes()
  if hashlib.sha256(b).hexdigest()!=raw.get('sha256'):raise ValueError('跳过分类证据哈希不符')
  page=json.loads(gzip.decompress(b));url=urlsplit(page.get('url',''))
  if e.get('reason')!='subscription_required' or url.hostname!='wing.coupang.com' or url.path!='/tenants/business-insight/category-analysis/detail' or parse_qs(url.query).get('c_code')!=[e['c_code']] or page.get('breadcrumb') or page.get('rows') or not any(t in page.get('text','') for t in ('立即订阅查看详情','지금 구독하고 확인')):raise ValueError('缺少对应分类的订阅限制证据')
 counts={'products':0,'keywords':0,'raw':0};unavailable=[]
 for e in entries:
  d=json.loads(inside(root,e['file']).read_text())
  if d.get('c_code')!=e['c_code']:raise ValueError('分类文件身份不符')
  for kind in ('products','keywords'):
   tab=d[kind];counts[kind]+=len(tab['rows'])
   if tab['status'] not in ('complete','data_unavailable') or not tab['pages']:raise ValueError('数据集缺少成功状态或原始证据')
   if tab['status']=='data_unavailable':unavailable.append({'c_code':e['c_code'],'kind':kind})
   for raw in tab['pages']:
    b=inside(root,raw['path']).read_bytes()
    if hashlib.sha256(b).hexdigest()!=raw['sha256']:raise ValueError('原始归档哈希不符')
    json.loads(gzip.decompress(b));counts['raw']+=1
 for filename,key in [('商品榜单.csv','products'),('关键词搜索量.csv','keywords')]:
  with (root/filename).open(encoding='utf-8-sig') as f:count=sum(1 for _ in csv.DictReader(f))
  if count!=counts[key]:raise ValueError('CSV与分类JSON条数不一致')
 return {'status':'verified','requested_categories':len(expected),'categories':len(entries),'counts':counts,'unavailable':unavailable,'skipped':skipped}

def numeric(value):
 s=str(value if value is not None else '').replace(',','').replace('₩','').strip()
 try:n=float(s[:-1])*10000 if s.endswith('万') else float(s.rstrip('%'))
 except ValueError:return None
 return n if math.isfinite(n) else None

def compare_rows(old,new,keys,metrics):
 def group(rows):
  d=defaultdict(list)
  for r in rows:d[tuple(r.get(k,'') for k in keys)].append(r)
  return d
 a,b=group(old),group(new);out=[]
 for key in sorted(a.keys()|b.keys()):
  left,right=a.get(key,[]),b.get(key,[])
  status='两期唯一匹配' if len(left)==len(right)==1 else ('多记录待核对' if len(left)>1 or len(right)>1 else '仅上期' if not right else '仅本期')
  if status=='两期唯一匹配' and '商品名称' in left[0] and left[0]['商品名称']!=right[0].get('商品名称'):status='标题或规格变化'
  src=(right or left)[0];r={k:src.get(k,'') for k in ('分类编号','分类路径','关键词','商品ID','商品名称','商品链接')};r.update(dict(zip(keys,key)));r['匹配状态']=status
  for metric in metrics:
   x=numeric(left[0].get(metric)) if len(left)==1 else None;y=numeric(right[0].get(metric)) if len(right)==1 else None
   delta=y-x if status=='两期唯一匹配' and x is not None and y is not None else None
   r.update({metric+'_上期':x,metric+'_本期':y,metric+'_差值':delta,metric+'_变化率':delta/x if delta is not None and x else None})
  out.append(r)
 return out

def safe_response(value):
 if isinstance(value,dict):return {k:'[REDACTED]' if re.search(r'token|cookie|password|secret|api.?key|authorization',k,re.I) else safe_response(v) for k,v in value.items()}
 if isinstance(value,list):return [safe_response(v) for v in value]
 return value

def normalize_lookup(pid,response):
 matches=[p for p in response.get('products',[]) if isinstance(p,dict) and str(p.get('product_id'))==pid] if isinstance(response.get('products'),list) else []
 p=matches[0] if response.get('ok') is True and len(matches)==1 else {}
 def valid(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
 sales,pv=p.get('sales_last_28d'),p.get('pv_last_28d');verified=p.get('product_total_verified') is True and p.get('metrics_scope_complete') is True and valid(p.get('product_sales_last_28d')) and valid(p.get('product_pv_last_28d'))
 return {'商品ID':pid,'状态':'已查得' if valid(sales) and valid(pv) else '指标缺失' if p else '未查得','查得近28天销量':sales if valid(sales) else None,'查得近28天PV':pv if valid(pv) else None,'代表价格KRW':p.get('price'),'来源':p.get('metrics_source'),'范围说明':p.get('metrics_scope_label'),'整链接总量已核验':verified,'已核验整链接销量':p.get('product_sales_last_28d') if verified else None,'已核验整链接PV':p.get('product_pv_last_28d') if verified else None,'指标观测时间':p.get('metrics_observed_at'),'接口查询时间':response.get('queried_at'),'代表item_id':p.get('representative_item_id',p.get('item_id')),'cache_hit':response.get('cache_hit'),'接口声明入库':response.get('persisted'),'错误':response.get('error')}

def save_csv(path,rows):
 with Path(path).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
