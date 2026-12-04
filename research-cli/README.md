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

也可以传入自己已有的完整分类编号目录，不必重复扫描。JSON要求：`status=complete`，`total=verified=routes条数`；每条 route 有唯一数字字符串 `c_code`，可带 `names`、`names_ko`、`indices`、`source_file`、`observed_at`。保留原目录的 source 信息，不内置某个店铺的763条数据。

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

同一天需要第二个独立快照时，明确提供新的 `--batch-name`；默认 `category_research`。已完成批次幂等返回；中断批次续跑，不手动改断点、不补零。点击失败不切换通道重放。暂无数据单列，订阅失效、验证码、登录、页面模块变化及内存安全阈值会中止。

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
