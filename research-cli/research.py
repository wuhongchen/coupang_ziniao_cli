"""Category research and optional ID lookup. No automatic platform writes or schedules."""
import argparse,csv,hashlib,json,os,re,sys,time,urllib.request,urllib.error
from pathlib import Path
from datetime import date,datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from research_data import validate_catalog,verify_batch,compare_rows,normalize_lookup,safe_response,save_csv

def write(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)

def check_page(info,profile,background=False,allow_subscription=False):
 import ziniao_preflight as p
 p.guard(info)
 if urlsplit(info.get('url','')).hostname!='wing.coupang.com' or profile['expected_title'] not in info.get('title',''):raise RuntimeError('STORE_PAGE_UNVERIFIED: 指定标签页店铺身份不符')
 if not background and info.get('visible')!='visible':raise RuntimeError('PAGE_NOT_VISIBLE: 请将指定采集标签切到前台；CLI不自动抢占窗口')
 if not (allow_subscription and urlsplit(info.get('url','')).path=='/tenants/business-insight/category-analysis/detail') and any(x in info.get('text','') for x in ('立即订阅查看详情','지금 구독하고 확인')):raise RuntimeError('SUBSCRIPTION_REQUIRED: 当前商业洞察订阅权限不可用')

def bind_manifest(out,profile,root_category,preset,routes):
 identity={'store_id':profile['store_id'],'root_category':root_category,'preset':preset,'catalog_codes_sha256':hashlib.sha256(json.dumps(sorted(r['c_code'] for r in routes)).encode()).hexdigest()}
 path=out/'manifest.json'
 if path.exists():
  m=json.loads(path.read_text())
  if any(m.get(k)!=v for k,v in identity.items()):raise ValueError('CHECKPOINT_SCOPE_MISMATCH: 店铺、分类或周期变化，请使用新的run-date或batch-name')
 else:write(path,{**identity,'status':'ready','started_at':datetime.now().astimezone().isoformat(),'results':{},'failures':{},'dataset_issues':{}})

def live(args):
 import ziniao_environment as env
 import ziniao_preflight as preflight
 from export_profiles import load_profile,browser_lease
 import wing_category_runtime as rt
 root=args.output_root
 if root is None or not args.target_id:raise ValueError('页面命令须提供--output-root和--target-id；不按列表顺序猜测店铺或标签')
 root=root.expanduser().resolve();profile=env.select_store(load_profile(root),args.store_id)
 out=root/'stores'/profile['browser_id']/args.run_date/args.batch_name
 if args.command!='doctor' and not args.root_category:raise ValueError('请提供页面显示的--root-category')
 with browser_lease(root):
  rt.configure(root,out,profile,args.target_id,args.root_category,getattr(args,'background',False))
  report={'status':'running'}
  def inspect():
   info=rt.ev('({url:location.href,title:document.title,visible:document.visibilityState,text:document.body.innerText,captcha:[...document.querySelectorAll("iframe[src*=captcha],input[name=captcha]")].some(e=>e.getClientRects().length)})')
   check_page(info,profile,getattr(args,'background',False),allow_subscription=args.command=='collect');return info
  try:
   report['environment']=preflight.doctor()
   stores=[s for s in preflight.store_items() if s['browser_id']==profile['browser_id'] and s['store_name']==profile['store_name']]
   if len(stores)!=1:raise RuntimeError('STORE_ACCOUNT_MISMATCH: 店铺ID与绑定名称不符')
   info=inspect();report.update(status='complete',identity_verified=True,target_id=args.target_id,url=info['url'])
  except Exception as exc:
   report.update(status='failed',error=env.redact(str(exc)));raise
  finally:write(out/'preflight.json',report)
  if args.command=='doctor':return {'status':'complete','identity_verified':True}
  if args.command=='collect':
   supplied=json.loads(args.catalog.read_text(encoding='utf-8'));routes=validate_catalog(supplied)
   bind_manifest(out,profile,args.root_category,args.preset,routes)
   catalog=out/'分类编号目录.json'
   if not catalog.exists():write(catalog,supplied)
   from wing_category_data_urls import run_urls
   run_urls(args.limit,retry_unavailable=args.retry_unavailable,codes=args.retry_code)
   m=json.loads((out/'manifest.json').read_text())
   if m['status']=='complete':
    result=verify_batch(out);write(out/'完整性核验.json',result);return {**result,'directory':str(out)}
   return {'status':m['status'],'saved_categories':len(m['results']),'failed_categories':len(m.get('failures',{})),'failures':m.get('failures',{}),'directory':str(out)}
  current=urlsplit(info['url'])
  if current.path!='/tenants/business-insight/category-analysis/detail':raise ValueError('请先用正常页面打开品类分析detail页，再执行分类发现；不复用其他模块')
  if args.command=='discover':
   from wing_category_discover_v2 import open_route
   cols=rt.ensure_menu();roots=cols[0]['nodes'];matches=[i for i,n in enumerate(roots) if n['name']==args.root_category and not n['disabled']]
   if len(matches)!=1:raise ValueError('一级分类名称不唯一或不可用')
   tree=rt.read('taxonomy_v2.json',{'status':'running','store_id':profile['store_id'],'root_category':args.root_category,'roots':roots,'branches':{},'leaves':[],'disabled':[]})
   if tree['store_id']!=profile['store_id'] or tree.get('root_category')!=args.root_category:raise ValueError('分类树范围不符')
   queue=[([args.root_category],[matches[0]])]
   while queue:
    names,indices=queue.pop(0);key='.'.join(map(str,indices))
    if key in tree['branches']:nodes=tree['branches'][key]['nodes']
    else:
     open_route(names,indices);nodes=rt.wait(lambda:(c[len(names)]['nodes'] if len(c)>len(names) else None) if (c:=rt.columns()) else None)
     tree['branches'][key]={'names':names,'indices':indices,'nodes':nodes}
    for i,node in enumerate(nodes):
     route={'names':names+[node['name']],'indices':indices+[i]}
     if node['disabled']:
      if route not in tree['disabled']:tree['disabled'].append(route)
     elif node['children']:queue.append((route['names'],route['indices']))
     elif route not in tree['leaves']:tree['leaves'].append(route)
    rt.write('taxonomy_v2.json',tree);print('DISCOVER '+str(len(tree['leaves'])),file=sys.stderr,flush=True)
   tree['status']='complete';rt.write('taxonomy_v2.json',tree);return {'status':'complete','leaf_routes':len(tree['leaves']),'directory':str(out)}
  tree=rt.read('taxonomy_v2.json')
  if not tree or tree['status']!='complete' or tree['store_id']!=profile['store_id'] or tree.get('root_category')!=args.root_category:raise ValueError('先完成同店铺同分支discover')
  if (out/'manifest.json').exists() and json.loads((out/'manifest.json').read_text()).get('results'):raise ValueError('批次已有数据；catalog不重置采集断点，请用新批次')
  if not (out/'manifest.json').exists():write(out/'manifest.json',{'status':'awaiting_category_codes','results':{},'failures':{}})
  from wing_category_codes import run_codes
  run_codes();catalog=rt.read('分类编号目录.json');routes=validate_catalog(catalog)
  # This phase has not collected datasets. Bind the next phase without editing results.
  write(out/'manifest.json',{'store_id':profile['store_id'],'root_category':args.root_category,'preset':args.preset,'catalog_codes_sha256':hashlib.sha256(json.dumps(sorted(r['c_code'] for r in routes)).encode()).hexdigest(),'status':'ready','results':{},'failures':{},'dataset_issues':{}})
  return {'status':'complete','category_codes':len(routes),'directory':str(out)}

def lookup(args):
 parsed=urlsplit(args.lookup_url)
 if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:raise ValueError('lookup-url须为不含凭据或查询参数的HTTPS接口')
 secret=os.environ.get(args.key_env)
 if not secret:raise ValueError('未设置指定的密钥环境变量')
 ids=[s.strip() for s in args.ids_file.read_text().splitlines() if s.strip()]
 if not ids or any(not re.fullmatch(r'[0-9]{1,20}',s) for s in ids) or len(set(ids))!=len(ids):raise ValueError('ids-file每行一个唯一数字商品ID')
 out=args.destination;out.mkdir(parents=True,exist_ok=True);results=[]
 for pid in ids:
  raw=out/'raw'/f'{pid}.json';raw.parent.mkdir(exist_ok=True)
  existing=json.loads(raw.read_text()) if raw.exists() else None
  if existing and (existing.get('product_id')!=pid or existing.get('endpoint')!=args.lookup_url):raise ValueError('已有查询归档身份或接口不符，请用新目录')
  if existing and normalize_lookup(pid,existing['response'])['状态']=='已查得':record=existing
  else:
   if existing:raw.rename(raw.with_name(pid+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
   payload={'token':secret+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d'),'product_id':pid,'force_refresh':True}
   request=urllib.request.Request(args.lookup_url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
   try:
    with urllib.request.urlopen(request,timeout=75) as response:body=json.loads(response.read(2*1024*1024));status=response.status
   except urllib.error.HTTPError as exc:
    status=exc.code
    try:body=json.loads(exc.read(2*1024*1024))
    except Exception:body={'ok':False,'error':'non_json_http_error'}
   except Exception as exc:status=None;body={'ok':False,'error':type(exc).__name__}
   if not isinstance(body,dict):body={'ok':False,'error':'invalid_response'}
   body=safe_response(body)
   # Drop any accidental credential echo in response strings as well.
   body=json.loads(json.dumps(body,ensure_ascii=False).replace(secret,'[REDACTED]'))
   record={'product_id':pid,'endpoint':args.lookup_url,'queried_at':datetime.now().astimezone().isoformat(),'http_status':status,'response':body};write(raw,record)
  if record.get('product_id')!=pid or record.get('endpoint')!=args.lookup_url:raise ValueError('已有查询归档身份或接口不符，请用新目录')
  row=normalize_lookup(pid,record['response']);row.update(原始文件=str(raw.relative_to(out)),SHA256=hashlib.sha256(raw.read_bytes()).hexdigest());results.append(row)
  save_csv(out/'销量PV补查.csv',results);print('LOOKUP '+str(len(results))+'/'+str(len(ids))+' '+row['状态'],file=sys.stderr,flush=True)
  if not raw.exists():raise RuntimeError('原始文件未写入')
  time.sleep(1)
 success=sum(r['状态']=='已查得' for r in results)
 result={'status':'complete_with_scope_limitations' if success==len(ids) and not all(r['整链接总量已核验'] for r in results) else 'complete' if success==len(ids) else 'partial','requested':len(ids),'success':success,'verified_totals':sum(r['整链接总量已核验'] for r in results)}
 write(out/'lookup_status.json',result);return result

def main(argv=None):
 import ziniao_environment as env
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-root',type=Path);p.add_argument('--target-id');p.add_argument('--root-category');p.add_argument('--run-date',default=str(date.today()));p.add_argument('--batch-name',default='category_research');p.add_argument('--preset',choices=['LAST_31_1_DAYS'],default='LAST_31_1_DAYS');env.options(p)
 sub=p.add_subparsers(dest='command',required=True)
 for name in ('doctor','discover','catalog'):sub.add_parser(name)
 c=sub.add_parser('collect');c.add_argument('--catalog',type=Path,required=True);c.add_argument('--limit',type=int);c.add_argument('--background',action='store_true',help='指定后台标签的页面控件操作，不抢占前台');c.add_argument('--retry-code',action='append',help='只补采指定分类，可重复；已成功榜单保留');c.add_argument('--retry-unavailable',action='store_true',help='重新检查平台暂无数据的榜单')
 v=sub.add_parser('verify');v.add_argument('directory',type=Path)
 c=sub.add_parser('compare');c.add_argument('--previous',type=Path,required=True);c.add_argument('--current',type=Path,required=True);c.add_argument('--destination',type=Path,required=True)
 q=sub.add_parser('lookup');q.add_argument('--ids-file',type=Path,required=True);q.add_argument('--lookup-url',required=True);q.add_argument('--key-env',required=True);q.add_argument('--destination',type=Path,required=True)
 i=sub.add_parser('catalog-import',help='从下载的官方XLSX导入去重分类编号')
 i.add_argument('--file',type=Path,required=True);i.add_argument('--destination',type=Path,required=True);i.add_argument('--chunk-size',type=int,default=100)
 a=sub.add_parser('backfill-shares',help='从已有归档补提取Search/Ad占比并核对，不访问网页')
 a.add_argument('--batch',type=Path,action='append',required=True);a.add_argument('--report',type=Path,required=True)
 a=sub.add_parser('audit',help='离线核对一个或多个显式批次的全部字段及原始证据')
 a.add_argument('--batch',type=Path,action='append',required=True);a.add_argument('--report',type=Path)
 a=sub.add_parser('analyze',help='核对通过后生成品类和关键词分析')
 a.add_argument('--batch',type=Path,action='append',required=True);a.add_argument('--destination',type=Path,required=True);a.add_argument('--focus',action='append');a.add_argument('--min-search',type=float,default=10000);a.add_argument('--min-clicks',type=float,default=3000);a.add_argument('--min-growth',type=float,default=5)
 args=p.parse_args(argv);date.fromisoformat(args.run_date)
 if not re.fullmatch(r'[A-Za-z0-9_-]+',args.batch_name):p.error('batch-name只能包含字母、数字、下划线和短横线')
 if getattr(args,'limit',None) is not None and args.limit<=0:p.error('limit须为正整数')
 if args.command=='catalog-import':
  from research_catalog import import_catalog
  result=import_catalog(args.file,args.destination,args.chunk_size)
 elif args.command=='backfill-shares':
  from research_shares import backfill
  if args.report.exists():raise ValueError('报告已存在，请用新文件名')
  result=backfill(args.batch);write(args.report,result)
 elif args.command=='audit':
  from research_audit import audit
  if args.report and args.report.exists():raise ValueError('核对报告已存在，请用新文件名')
  result=audit(args.batch)
  if args.report:write(args.report,result)
 elif args.command=='analyze':
  from research_analysis import analyze
  result=analyze(args.batch,args.destination,args.focus or ['家纺','宠物'],args.min_search,args.min_clicks,args.min_growth)
 elif args.command=='verify':result=verify_batch(args.directory)
 elif args.command=='compare':
  verify_batch(args.previous);verify_batch(args.current)
  before=json.loads((args.previous/'manifest.json').read_text());after=json.loads((args.current/'manifest.json').read_text())
  for field in ('store_id','root_category','preset'):
   if before.get(field) is not None and after.get(field) is not None and before[field]!=after[field]:raise ValueError('对比批次的店铺、分类分支或统计周期不一致')
  if args.destination.exists():raise ValueError('对比输出目录已存在，请使用独立新目录，不覆盖历史')
  args.destination.mkdir(parents=True);counts={}
  for name,keys,metrics in [('分类概览',['分类编号'],['搜索曝光量','点击量']),('关键词搜索量',['分类编号','关键词'],['搜索量','搜索曝光量','点击量','平均价格']),('商品榜单',['分类编号','商品ID'],['搜索曝光量','点击量','评论数','单品赢家'])]:
   def read(folder):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
   rows=compare_rows(read(args.previous),read(args.current),keys,metrics);save_csv(args.destination/(name+'对比.csv'),rows);counts[name]=len(rows)
  result={'status':'complete','previous':str(args.previous),'current':str(args.current),'rows':counts,'note':'过去30天滚动快照差值，不是新增销量；跨类目搜索量不累加，标题变化和重复匹配不计算增长'};write(args.destination/'对比说明.json',result)
 elif args.command=='lookup':result=lookup(args)
 else:
  with env.environment(args):result=live(args)
 print(json.dumps(result,ensure_ascii=False));return 0 if result['status'] not in ('failed','partial','complete_with_issues') else 1

if __name__=='__main__':
 try:sys.exit(main())
 except Exception as exc:
  import ziniao_environment as env
  print(json.dumps({'status':'failed','error':env.redact(str(exc))},ensure_ascii=False),file=sys.stderr);sys.exit(1)
