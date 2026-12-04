from wing_category_runtime import *

def open_route(names,indices,leaf=False):
 ensure_menu()
 for depth,(name,index) in enumerate(zip(names,indices)):
  expected_branch=not(leaf and depth==len(names)-1)
  ok=ev('''(()=>{document.querySelectorAll('[data-category-node]').forEach(e=>e.removeAttribute('data-category-node'));const c=[...document.querySelectorAll('div[class*="_container_rv7uz_"]')][%d];const e=c?.children[%d];if(!e||e.innerText.trim()!==%s||e.className.includes('disabled')||!!e.querySelector('i[title="arrow-right"]')!==%s)return false;e.scrollIntoView({block:'nearest',inline:'nearest'});e.setAttribute('data-category-node','true');return true})()'''%(depth,index,json.dumps(name,ensure_ascii=False),'true' if expected_branch else 'false'))
  if not ok:raise RuntimeError('分类路径位置/名称/类型不一致，停止猜测：'+str(names))
  click('[data-category-node="true"]')
  if expected_branch:wait(lambda:len(columns())>depth+1)
 return columns()
