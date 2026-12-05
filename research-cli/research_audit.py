"""Read-only, field-level audit of explicitly selected category batches."""
import collections,csv,gzip,hashlib,json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from research_data import inside,validate_catalog
from research_tables import render_tables
from research_shares import extract_shares

EMPTY_TEXT=('尚無可用資料','没有足够','数据不足','暂无数据','搜索量不足','不满足','没有数据','无法提供','데이터가 없습니다')
def audit(directories):
 issues=[];warnings=[];counts=collections.Counter();statuses=collections.Counter();dates=collections.Counter()
 expected=set();saved=set();skipped=set();stores=set();presets=set();seen_dirs=set();empty=[]
 def problem(code,check,detail):issues.append({'code':code,'check':check,'detail':str(detail)})
 def valid_url(url,code):
  u=urlsplit(url);return u.hostname=='wing.coupang.com' and u.path=='/tenants/business-insight/category-analysis/detail' and parse_qs(u.query).get('c_code')==[code]
 for directory in directories:
  root=Path(directory).resolve()
  if root in seen_dirs:problem('', 'duplicate_batch',root);continue
  seen_dirs.add(root)
  try:
   m=json.loads((root/'manifest.json').read_text());routes=validate_catalog(json.loads((root/'分类编号目录.json').read_text()))
   expected.update(r['c_code'] for r in routes);stores.add(m.get('store_id'));presets.add(m.get('preset'))
   if m.get('failures'):problem('', 'unresolved_failures',root)
   if m.get('dataset_issues'):problem('', 'dataset_issues',root)
   if m.get('status')!='complete':warnings.append({'check':'batch_status','directory':str(root),'status':m.get('status')})
   local_expected={r['c_code'] for r in routes}
   for e in m.get('skipped',{}).values():
    code=e['c_code']
    if code in saved|skipped:problem(code,'duplicate_category',root)
    skipped.add(code);ref=e['evidence'];raw=inside(root,ref['path']).read_bytes();page=json.loads(gzip.decompress(raw))
    if hashlib.sha256(raw).hexdigest()!=ref['sha256'] or not valid_url(page.get('url',''),code):problem(code,'skip_evidence',root)
    if code not in local_expected or e.get('reason')!='subscription_required' or page.get('rows') or page.get('breadcrumb') or not any(t in page.get('text','') for t in ('立即订阅查看详情','지금 구독하고 확인')):problem(code,'subscription_evidence',root)
   for e in m.get('results',{}).values():
    code=e['c_code']
    if code in saved|skipped:problem(code,'duplicate_category',root)
    saved.add(code);d=json.loads(inside(root,e['file']).read_text());counts['categories']+=1
    if code not in local_expected or d.get('c_code')!=code or d.get('breadcrumb')!=e.get('names') or not d.get('breadcrumb') or d['breadcrumb'][0]!=m.get('root_category'):problem(code,'category_identity',root)
    if not valid_url(d.get('url',''),code) or d.get('preset')!=m.get('preset'):problem(code,'category_scope',root)
    dates[d.get('observed_at','unknown')[:10]]+=1;category_summaries=[];share_evidence=[]
    for field,kind in [('products','product'),('keywords','keyword')]:
     tab=d[field];rows=tab['rows'];counts[field]+=len(rows);statuses[field+':'+tab['status']]+=1
     if len(rows)!=e.get(field) or tab['status']!=e.get('product_status' if field=='products' else 'keyword_status'):problem(code,'manifest_count_or_status',field)
     if tab['status'] not in ('complete','data_unavailable'):problem(code,'dataset_status',field)
     if not tab.get('pages'):problem(code,'missing_evidence',field)
     source_rows=[];html_ranks=[];evidence_text=[]
     for page_number,ref in enumerate(tab['pages'],1):
      raw=inside(root,ref['path']).read_bytes();counts['raw_pages']+=1
      if hashlib.sha256(raw).hexdigest()!=ref['sha256']:problem(code,'hash',ref['path'])
      page=json.loads(gzip.decompress(raw));evidence_text.append(page.get('text',''));category_summaries.append(page.get('summary'));share_evidence.append((page.get('summary'),extract_shares(page.get('text','')),ref))
      if not valid_url(page.get('url',''),code) or page.get('breadcrumb')!=d.get('breadcrumb'):problem(code,'raw_identity',ref['path'])
      for row in page.get('rows',[]):
       source_rows.append({**row,'page':page_number})
       if row.get('kind')!=kind:problem(code,'raw_tab_kind',ref['path'])
      for chunk in re.findall(r'<div\b[^>]*class="[^"]*_container_1a03u_[^"]*"[^>]*>(.*?)</div>',page.get('grid_html') or '',re.S):
       text=re.sub('<[^>]*>','',chunk).strip()
       if text.isdigit():html_ranks.append(int(text))
     if source_rows!=rows:problem(code,'raw_rows_mismatch',field)
     ids=[(r['rank'],r.get('url') or r['title']) for r in rows]
     if len(ids)!=len(set(ids)):problem(code,'duplicate_rows',field)
     ranks=[int(r['rank']) for r in rows]
     if ranks and html_ranks!=ranks:problem(code,'html_rank_mismatch',field)
     elif ranks and ranks!=list(range(1,len(ranks)+1)):warnings.append({'code':code,'check':'rank_gaps_in_source','tab':field})
     if tab['status']=='data_unavailable':
      empty.append({'code':code,'tab':field})
      if rows or not evidence_text or not all(any(t in text for t in EMPTY_TEXT) for text in evidence_text):problem(code,'unavailable_evidence',field)
     elif tab['status']=='complete' and not rows:problem(code,'empty_complete',field)
    if d.get('summary') not in category_summaries:problem(code,'summary_evidence','分类概览与归档页面不一致')
    shares=d.get('chart_shares')
    if shares is not None:
     matching=[ref for summary,values,ref in share_evidence if summary==d.get('summary') and values==shares and values is not None]
     if not matching or (d.get('chart_shares_source') and d['chart_shares_source'] not in matching):problem(code,'chart_shares_evidence','占比或来源与同一概览归档不一致')
     else:counts['chart_shares']+=1
    else:warnings.append({'code':code,'check':'chart_shares_missing'})
   tables=render_tables(root,m)
   for name,expected_rows in tables.items():
    path=root/(name+'.csv')
    # Old batches did not produce the empty subscription table.
    if name=='跳过分类' and not expected_rows and not path.exists():continue
    with path.open(encoding='utf-8-sig',newline='') as f:
     reader=csv.DictReader(f);actual=list(reader);headers=reader.fieldnames or []
    expected_headers=list(dict.fromkeys(k for row in expected_rows for k in row))
    if headers!=expected_headers:problem('', 'csv_headers',path)
    counts['csv_rows']+=len(actual)
    if len(actual)!=len(expected_rows):problem('', 'csv_count',path)
    for line,(a,b) in enumerate(zip(actual,expected_rows),2):
     bad=[k for k in set(headers)|set(expected_headers) if a.get(k,'')!=str(b.get(k) if b.get(k) is not None else '')]
     if bad:problem(b.get('分类编号',''),'csv_values',f'{path.name}:{line} {bad}')
  except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:problem('', 'unreadable_batch',f'{root}: {exc}')
 if len(stores)!=1 or None in stores:problem('', 'store_scope','所有批次必须绑定同一店铺')
 if len(presets)!=1 or None in presets:problem('', 'preset_scope','所有批次必须使用相同统计窗口')
 if expected!=saved|skipped:problem('', 'coverage',{'missing':sorted(expected-saved-skipped),'extra':sorted((saved|skipped)-expected)})
 return {'status':'failed' if issues else 'verified','counts':dict(counts),'requested_categories':len(expected),'saved_categories':len(saved),'skipped_categories':len(skipped),'tab_statuses':dict(statuses),'capture_dates':dict(dates),'issues':issues,'warnings':warnings,'empty_tabs':empty,'sources':[str(p) for p in sorted(seen_dirs)],'note':'离线核对归档与导出一致性，不代表成交销量核验。跨日滚动窗口不视为同一时点。'}
