# 分类选品研究 CLI

`wing-research` 将分类目录发现、按 c_code 逐页采集、两期快照对照，以及可选商品ID销量/PV补查拆成独立命令。复用仓库现有店铺配置、紫鸟认证环境与浏览器互斥锁；不改原来的 `wing-ops` / `wing-export`。

不携带任何店铺配置、历史分类表、商品清单、业务数据、密钥或登录态。没有定时任务，没有调价、广告设置或下单动作。分类采集只通过紫鸟正常页面，不直接请求 Wing 数据接口。

## 安装与店铺绑定

Python 3.10+，按仓库根 README 安装 requirements；紫鸟客户端、ziniao-cli 与终端授权均需就绪。

```bash
export WING_OPS_PYTHON="$PWD/.venv/bin/python"
RESEARCH="$PWD/research-cli/wing-research"
# DATA_ROOT、店铺及下载目录由你提供，不能使用同一目录绑定多个店铺。
./export-cli/wing-export --output-root "$DATA_ROOT" --configure \
  --browser-id "$BROWSER_ID" --store-name "$STORE_NAME" \
  --expected-title "$EXPECTED_WING_TITLE" --download-dir "$DOWNLOAD_DIR"
ziniao-cli page list --store-id "$BROWSER_ID"
```

从页面列表确定需要的 `TARGET_ID`，将该采集标签切到前台。CLI 默认选择并不保证标签在前台；不自动抢占其他任务的窗口。后续每条页面命令都会先核验 doctor、授权店铺ID和名称、指定标签页的 Wing 身份及可见性。使用既有动态认证时，把 `--ziniao-api-key-env 变量名` 或 `--ziniao-config-dir 目录` 加在子命令之前，不传明文Key。

## 命令

全局选项放在子命令前。`RUN_DATE` 是存储批次日期，不是历史查询窗口。`ROOT_CATEGORY` 必须是当前页面显示的一级分类名称，例如 `玩具/爱好`。当前榜单选择器针对 Wing 中文界面，未承诺其他语言自动兼容。

### 1. 检查环境

```bash
"$RESEARCH" --output-root "$DATA_ROOT" --store-id "$BROWSER_ID" \
  --target-id "$TARGET_ID" --run-date "$RUN_DATE" doctor
```

### 2. 扫描分类树

先在指定标签正常打开品类分析 detail 页面，再执行：

```bash
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" discover
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" catalog
```

`discover` 按位置和名称保存分类树，保留同名分支。`catalog` 逐个末级路径通过正常分类选择器读取 URL 中的 c_code，不猜测编号。恢复时复用已保存分类树和 code_map；批次已有榜单数据时不再重建目录。

### 3. 按分类编号逐页采集

```bash
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" \
  collect --catalog "$CATALOG_JSON" --limit 2
# 去掉 --limit，以同一命令继续剩余分类。
```

也可以传入自己已有的完整分类编号目录，不必重复扫描。JSON要求：`status=complete`，`total=verified=routes条数`；每条 route 有唯一数字字符串 `c_code`，可带 `names`、`names_ko`、`indices`、`source_file`、`observed_at`。保留原目录的 source 信息，不内置某个店铺的分类编号或数据。

采集过去30天页面可见的分类概览、商品榜单与Top关键词（含搜索量、曝光、点击、页面价格等）。不展开每个商品的Top10关键词，不把榜单点击称为PV，不从类目数据推算销量。

输出位置：

```text
DATA_ROOT/
  state/store_profile.json
  stores/BROWSER_ID/RUN_DATE/category_research/
    preflight.json
    taxonomy_v2.json / code_map/       # 扫描时生成
    分类编号目录.json / manifest.json
    categories/C_CODE.json
    raw/C_CODE/*.json.gz              # SHA256记录在分类JSON中
    分类目录.csv / 分类概览.csv
    商品榜单.csv / 关键词搜索量.csv
    完整性核验.json                    # 全部完成并校验后才生成
```

同一天需要第二个独立快照时，明确提供新的 `--batch-name`；默认 `category_research`。已完成批次幂等返回；中断批次续跑，不手动改断点、不补零。默认使用前台页面操作；明确指定 `--background` 时使用后台标签唯一可见布局控件的页面点击处理器，身份和页面模块仍须核验。暂无数据单列；采集中某分类明确显示订阅限制时，保存对应页面及哈希，写入 `跳过分类.csv` 后继续，不开通订阅。doctor入口检查发现未订阅、验证码、登录、页面模块变化及内存安全阈值仍会中止。collect可从已核实身份的分类订阅detail页导航到下一个待采分类，以支持订阅跳过后的分批续跑。最终核验分别报告实际采集与订阅跳过数量，其他错误不能作为订阅跳过。

### 4. 完整性核验与对比

```bash
"$RESEARCH" verify "$BATCH_DIR"
"$RESEARCH" compare --previous "$PREVIOUS_BATCH" --current "$CURRENT_BATCH" \
  --destination "$NEW_COMPARISON_DIR"
```

离线命令不访问紫鸟。核验精确分类覆盖、manifest状态、gzip哈希、JSON解析和CSV条数。对比只接受完整且通过核验的批次；按分类编号、同分类韩文词、同分类商品ID对齐。重复、新增、退出、标题/规格变化分别标注，不把缺失补零，不合并韩文空格差异。输出三张中文CSV及对比说明；百分比列为小数比例。滚动30天差值不是两次采集之间的新增销量，跨类目搜索量不累加。

### 5. 可选：商品ID销量/PV补查

这一步调用使用者提供的、已授权的商品查询服务，**不直接访问 Wing 数据接口**。接口必须支持 `POST` JSON：`token=密钥+北京时间当日YYYY-MM-DD`、`product_id`、`force_refresh=true`。接口地址和密钥不内置。

```bash
# PRODUCT_IDS_FILE：你本地的文本文件，每行一个唯一商品ID。
# 在本地安全设置 MY_LOOKUP_KEY，不要将密钥写到命令历史或文件。
"$RESEARCH" lookup --ids-file "$PRODUCT_IDS_FILE" \
  --lookup-url "$LOOKUP_HTTPS_URL" --key-env MY_LOOKUP_KEY \
  --destination "$LOOKUP_BATCH_DIR"
```

每个ID独立保存脱敏响应和SHA256，生成 `销量PV补查.csv` 与 `lookup_status.json`。成功ID幂等复用，失败ID再运行时保留原失败归档并重试。要获取更新日期的数据，使用新的独立目录。401、429、超时、缺失值不会改查其他ID或凭据；失败不会伪装成零。

保留 `metrics_source`、`metrics_observed_at`、`metrics_scope_label`、代表item、cache_hit、persisted等原始口径。只有服务同时明确 `product_total_verified=true`、`metrics_scope_complete=true`，才展示其已核验整链接总量。未核验时查得销量/PV仍可查看，但不宣称全SKU总量。接口声明入库成功不等于本工具另行做了数据库读回。不能把28天销量/PV和30天点击合成转化率，也不自动给出利润结论。

## 验证与限制

```bash
python3 -m unittest discover -s research-cli/tests -v
python3 -m compileall -q research-cli
```

测试使用虚构记录和模拟接口。历史采集原始文件可通过verify命令只读核验；测试通过不代表当前账户仍有商业洞察权限。页面结构或语言变化时需重新核验选择器，不绕过验证码或权限。

### 采集失败与重试

品类页面加载或分页超时、临时 CDP/标签页错误，每个类目最多尝试 3 次（首次失败等待 3 秒，第二次等待 6 秒），日志显示 `RETRY`。耗尽尝试后显示 `FAILED_CONTINUE`，将类目编号、错误、时间和尝试次数写入 `manifest.json` 的 `failures`，继续后续类目。详细尝试记录保存在 `diagnostics/retries/`。

分批 `--limit` 续跑会保存下一类目位置，避免失败类目阻塞后续批次。整轮仍有失败时状态为 `partial`，不标记为完成；重新运行可补采失败类目，成功后清除故障记录，已成功类目不重复采集。登录失效、店铺身份或页面模块变化、内存安全阈值仍会停止，需恢复环境后续跑。确认需要订阅的类目仍单独跳过。

## 官方目录 → 采集 → 核对 → 分析

以下命令不依赖临时脚本。先从 Wing 正常下载官方分类 Excel，按一级分类分别导入；官方表同一编号可能有多行，导入按编号去重、校验路径冲突并保留原文件 SHA256，不把表格行数当分类数。此目录是候选范围，不表示所有页面都有权限或数据。

```bash
"$RESEARCH" catalog-import --file "$OFFICIAL_XLSX" --destination "$CATALOG_DIR" --chunk-size 100
# 输出 catalog.json（完整范围）及 part_000.json 等分批目录。
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" --batch-name category_part_000 \
  collect --catalog "$CATALOG_DIR/part_000.json" --background
```

每个分批目录使用独立 `--batch-name`。后续分批复用明确选择的同一店铺标签，顺序执行；本版本不提供多标签并发调度。不中断其他采集进程来抢锁。`--background` 不自动创建/关闭标签；标签丢失仍记录失败，不会猜测另一个标签。

### 定点补采和重新检查暂无数据

```bash
# 自动跳过成功榜单，补采指定分类的失败/页面错误榜单；编号必须来自当前目录。
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" --batch-name "$BATCH_NAME" \
  collect --catalog "$CATALOG_JSON" --retry-code "$CATEGORY_CODE" --background
# 也重新检查指定分类的“暂无数据”榜单；不填零，不把空榜单标成采集失败。
"$RESEARCH" --output-root "$DATA_ROOT" --target-id "$TARGET_ID" \
  --root-category "$ROOT_CATEGORY" --run-date "$RUN_DATE" --batch-name "$BATCH_NAME" \
  collect --catalog "$CATALOG_JSON" --retry-code "$CATEGORY_CODE" --retry-unavailable --background
```

`--retry-code` 可重复；不传则处理当前目录全部待处理类目。`--retry-unavailable` 可以用于已完成批次。已成功的另一张榜单保留旧数据与原采集时间；更新的榜单单独记录 `observed_at` 和原始归档时间。页面明确“发生了错误”也进入3次尝试，耗尽后保留诊断并继续；平台明确暂无数据不反复自动请求。

### 全量数据核对

```bash
"$RESEARCH" audit --batch "$BATCH_A" --batch "$BATCH_B" --report "$NEW_AUDIT_JSON"
```

显式传入本次需要合并核对的批次，可跨一级分类，但必须同店铺、同统计窗口。不要混入试采重复批次；重复类目、身份不符、范围遗漏、文件损坏或CSV字段错位会失败。支持将早期部分批次与后续补充批次一起核对，按所有目录的编号并集核验覆盖，不要求每个旧批次状态都为complete；状态差异会列为警告。

核对分类路径/编号、原始gzip哈希和页面URL、完整行与指标、CSV各字段、暂无数据和订阅跳过证据。排名跳号如果与原始HTML一致会列为警告，不误报采集漏行。输出包含异常、警告、各榜单状态、采集日期和计数；失败退出码为1，核对通过为0。原有 `verify` 是较轻量的单批次发布检查，深度检查使用 `audit`。

### 自动基础分析

```bash
"$RESEARCH" analyze --batch "$BATCH_A" --batch "$BATCH_B" \
  --destination "$NEW_ANALYSIS_DIR" --focus 家纺 --focus 宠物 \
  --min-search 10000 --min-clicks 3000 --min-growth 5
```

先执行同样的深度核对，失败则不发布分析。输出 `分析报告.md`、`分析数据.json`、`类目统计.csv`、`关键词去重统计.csv`、`核对结果.json`。输出目录必须是新目录。

默认关注家纺和宠物；`--focus` 可重复，其他值按分类路径文本筛选。家纺映射床品、地毯/垫子、窗帘/床帘、靠垫/坐垫、布艺小物/布套五分支，也包含配件。所有分类始终保留在全量统计中。

报告展示类目点击排名、搜索与点击双增长关键词，以及“关键词上涨但类目下降”的分歧。候选门槛为搜索量至少min-search、点击至少min-clicks、搜索增长严格大于min-growth且点击增长大于0；不是平台评分或自动选品决策。关键词跨类目保留该范围内点击最高的一条，不求和；空格变体不合并。商品样本前5点击占比不等于品牌或全市场份额。品牌词、机器翻译、产品规格、成本与利润仍需人工核实。采集跨日会明确显示日期，不将滚动30天快照解释为同一时点。

成功榜单会立即写入分类JSON，即使另一榜单失败也保留已完成工作；manifest仍记录未解决失败，不会因此把部分分类标为完整。

### 补提取历史 Search / Ad 占比

```bash
./wing-research backfill-shares --batch /path/to/batch1 --batch /path/to/batch2 --report /path/to/new-report.json
./wing-research analyze --batch /path/to/batch1 --batch /path/to/batch2 --destination /path/to/new-analysis
```

补提取只读取已有原始页面，先核对所有批次，再补充类目 JSON 和分类概览 CSV；不修改原始归档或 SHA256。只接受与类目身份及概览一致的归档，占比必须为 0–100，合计允许页面四舍五入误差（0.02 个百分点）。冲突停止，缺失或页面 No Data（包括 Search/Ad 都为0的占位值）保留未知。重复执行不会累加或重复插入。

后续采集自动提取概览的 `chart_shares.Search` / `chart_shares.Ad`（百分数，例如 44.01），audit 核对原始证据；analyze 在 JSON、CSV 和报告类目表中显示 Search/Ad 占比及覆盖率。历史补提取另存 `chart_shares_source`，保留原归档路径、SHA256 与已有归档时间。占比不是店铺广告 ROAS、点击占比或自然成交占比，不能跨类目累加，也不直接作为加预算依据。
