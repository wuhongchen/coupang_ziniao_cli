(()=>{
const txt=e=>e?.innerText?.trim()||'';
for(const a of document.querySelectorAll('a[class*="_item_1hloa_"]')){if(txt(a)==='Top竞争商品')a.setAttribute('data-category-tab','product');if(txt(a)==='Top关键词')a.setAttribute('data-category-tab','keyword')}
for(const e of document.querySelectorAll('div[class*="_container_1dsck_"]'))if(/^单页显示\d+个$/.test(txt(e)))e.setAttribute('data-category-size','true');
const metric=e=>{const badge=e.querySelector('[class*="_badge_1agud_"]');const svg=badge?.querySelector('svg');const sy=svg?.style.getPropertyValue('--69ed21aa').trim();return {label:txt(e.querySelector('[class*="_label_1agud_"]')),value:txt(e.querySelector('[class*="_value_1agud_"]')),change:txt(badge),direction:sy==='-1'?'down':sy==='1'?'up':null,text:txt(e)}};
const crumb=[...document.querySelectorAll('[class*="_category-wrapper_"] p')].map(txt);
const prod=document.querySelector('[class*="_container_kapka_"]');
const key=document.querySelector('[class*="_container_aeewc_"]');
const grid=prod||key;let rows=[];
if(grid){let row=null;for(const e of grid.children){let isP=e.className.includes('_product_uy9rq_'),isK=e.className.includes('_keyword_wl11c_');if(isP||isK){row={kind:isP?'product':'keyword',rank:txt(e.querySelector('[class*="_container_1a03u_"]')),title:txt(e.querySelector(isP?'a[href*="coupang.com/vp/products"]':'[class*="_name_wl11c_"]')),info:txt(e),url:e.querySelector('a[href*="coupang.com/vp/products"]')?.href||null,image:e.querySelector('img')?.getAttribute('src')||null,metrics:[],raw_cells:[txt(e)]};rows.push(row)}else if(row){row.raw_cells.push(txt(e));for(const m of e.querySelectorAll('[class*="_container_1agud_"]'))row.metrics.push(metric(m))}}}
const summary=[...document.querySelectorAll('[class*="_container_1agud_"]')].filter(e=>!grid?.contains(e)).map(metric);
const pagination=[...document.querySelectorAll('a')].filter(e=>/^\d+$/.test(txt(e))&&e.getClientRects().length).map(e=>({text:txt(e),cls:e.parentElement.className,selected:e.getAttribute('aria-current')}));
const tab=[...document.querySelectorAll('a[class*="_item_1hloa_"]')].map(e=>({text:txt(e),cls:e.className}));
return {diagnostics:{dom_nodes:document.getElementsByTagName('*').length,heap_used:performance.memory?.usedJSHeapSize||null,heap_limit:performance.memory?.jsHeapSizeLimit||null},url:location.href,breadcrumb:crumb,title:document.title,summary,tab,rows,pagination,selectors:[...document.querySelectorAll('[class*="_label_1y81n_"]')].map(txt),text:document.body.innerText,grid_html:grid?.outerHTML||null};
})()
