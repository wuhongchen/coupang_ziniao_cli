"""Recover overview legend percentages without changing immutable page archives."""
import gzip,hashlib,json,re,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from research_data import inside,save_csv

def extract_shares(text):
 head=re.split(r'Top竞争商品|Top关键词|Top品牌',text, maxsplit=1)[0]
 if re.search(r'\bNo Data\b',head,re.I):return None
 pairs=re.findall(r'\bSearch\s+(\d+(?:\.\d+)?)\s*%\s+Ad\s+(\d+(?:\.\d+)?)\s*%',head)
 if len(pairs)!=1:return None
 search,ad=map(float,pairs[0])
 if not (0<=search<=100 and 0<=ad<=100 and abs(search+ad-100)<=0.021):return None
 return {'Search':search,'Ad':ad}

def archive_shares(root,doc):
 candidates=[]
 for kind in ('products','keywords'):
  for ref in doc[kind]['pages']:
   raw=inside(root,ref['path']).read_bytes()
   if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise ValueError('归档校验失败: '+ref['path'])
   page=json.loads(gzip.decompress(raw))
   u=urlsplit(page.get('url',''));expected=urlsplit(doc['url']);q=parse_qs(u.query);eq=parse_qs(expected.query)
   if (u.scheme,u.netloc,u.path)!=(expected.scheme,expected.netloc,expected.path) or any(q.get(k)!=eq.get(k) for k in ('c_code','preset')) or page.get('breadcrumb')!=doc['breadcrumb']:raise ValueError('归档类目身份不符: '+ref['path'])
   shares=extract_shares(page.get('text',''))
   if page.get('summary')==doc['summary'] and shares is not None:candidates.append((shares,ref))
 if not candidates:return None,None
 if any(s!=candidates[0][0] for s,_ in candidates):raise ValueError('同一概览存在冲突占比，需人工核对')
 return candidates[-1]

def backfill(directories):
 from research_tables import render_tables
 from research_audit import audit
 print('SHARES 核对补提取前数据',file=sys.stderr,flush=True)
 checked=audit(directories)
 if checked['status']!='verified':raise ValueError('补提取前数据核对失败')
 staged=[];missing=[]
 for folder in directories:
  root=Path(folder);m=json.loads((root/'manifest.json').read_text())
  print('SHARES 读取归档 '+str(root),file=sys.stderr,flush=True)
  for e in m['results'].values():
   path=inside(root,e['file']);d=json.loads(path.read_text());shares,ref=archive_shares(root,d)
   if shares is None:missing.append(e['c_code']);continue
   staged.append((path,shares,ref))
 # Validate every archive before writing; never alter raw files or their hashes.
 for path,shares,ref in staged:
  d=json.loads(path.read_text());d['chart_shares']=shares;d['chart_shares_source']=ref
  tmp=path.with_suffix('.json.tmp');tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2));tmp.replace(path)
 for folder in directories:
  root=Path(folder);m=json.loads((root/'manifest.json').read_text())
  rows=render_tables(root,m)['分类概览'];tmp=root/'分类概览.csv.tmp';save_csv(tmp,rows);tmp.replace(root/'分类概览.csv')
 print('SHARES 写入完成，核对补提取后数据',file=sys.stderr,flush=True)
 checked=audit(directories)
 return {'status':checked['status'],'extracted':len(staged),'missing':missing,'audit':checked}
