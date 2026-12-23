# FOF99 网页净值抓取说明

本文记录如何不通过官方 SDK、直接复用 `mp.fof99.com` 基金详情页背后的网页接口抓取净值数据。

项目约定：`fof99/` 是供应商 SDK 目录，网页抓取能力放在项目根目录 `scraper.py`，不要放进 `fof99/`。

## 适用场景

官方 SDK 有调用次数限制，或者需要抓取网页详情页已经展示的净值表时，可以使用本方法。

该方法不需要每次打开浏览器，但需要有效的 FOF99 网页登录 token。token 默认从本机 FOF99 Token Hub 获取。

## 已验证页面

```text
https://mp.fof99.com/fund/view/1efcf35e914e1b54
```

页面中“净值分析”表格对应接口：

```text
GET https://api.huofuniu.com/newgoapi/fund/priceList
```

## 请求参数

```text
token=<网页登录 token>
fid=1efcf35e914e1b54
source=1 或 2
order=1
page=1
pagesize=500
```

说明：

- `fid` 来自基金详情页 URL：`/fund/view/{fid}`。
- `source=1` 可抓平台净值；`source=2` 可抓团队/公司净值。
- `scraper.py` 默认自动选择：先尝试 `source=2`，若无数据再尝试 `source=1`。
- `order=1` 为按日期倒序，和页面显示一致。
- `page/pagesize` 用于分页；`scraper.py` 会自动翻页直到取完 `total`。

## 请求头（User-Agent 必须像浏览器）

`api.huofuniu.com` 的网页接口除 token 外还会按 `User-Agent` 过滤请求：

```text
User-Agent: Mozilla/5.0 ...        -> error_code=0, data.list 正常返回
User-Agent: python-requests/2.x    -> error_code=0, data=null（看起来像“没有数据”）
User-Agent 缺失或为空             -> error_code=0, data=null
```

这种失败既不带非零 `error_code` 也不带错误文案，非常容易误判成“token 过期”或“接口没有数据”。结论：

- 鉴权只依赖查询参数 `token`；`access-token` 请求头可有可无。`FOF99Api.search_fund()` 同样必须在查询参数中传入 token。
- `User-Agent` 必须显式设置为浏览器 UA；`FOF99Api._web_headers()` 已统一处理，新增网页接口时复用该方法，不要手写只带 token 的 headers。
- `error_code=0` 且 `data=null` 表示请求被拦截或 token 无效，**不是**“查无数据”；`FOF99Api` 会抛出 `FOF99ApiError` 明确报出。
- token 缺失或失效时接口返回 `error_code=-4`（`token required.` / `token check fail`）。

## 管理人接口的 active 过滤

`company/advancedlist` 默认 `active=1` 只返回正常运作的管理人；已注销管理人（`cancel_date` 非空）只有 `active=-1` 才能查到。`get_company_info_from_code()` 先查 `active=1`，没有精确匹配时再回退 `active=-1`；登记编号或名称都不匹配时不把列表首条当作目标，最终查不到才抛 `FOF99CompanyNotFound`。

## 字段映射

```text
pd  -> date            日期
pn  -> unit_nav        单位净值
cnw -> cumulative_nav  累计净值
cn  -> adjusted_nav    复权净值
pc  -> change_pct      涨跌幅
```

接口返回的 `pc` 是小数形式，例如 `0.001183432`。`scraper.py` 会转换为百分点，即 `0.1183432`。

## Token 配置

默认向本机 FOF99 Token Hub（`http://127.0.0.1:18799`）获取当前 token，
调用方记为宿主仓库名（独立使用 SDK 时记为 `mall_sdk`）；不再读取 `.env` 或环境变量。

读取顺序：

1. 显式传入 `FOF99WebScraper(token=...)` / `FOF99Api(token=...)`（特殊任务或测试）
2. 本机 FOF99 Token Hub（`FOF99_HUB_URL` 仅允许回环地址）

请保持 token 与 Hub 登录时的浏览器 UA 一致；SDK 统一使用 `fof99_hub.USER_AGENT`。

## Python 用法

```python
from scraper import FOF99WebScraper

scraper = FOF99WebScraper()
df = scraper.get_fund_nav("1efcf35e914e1b54")
print(df.head())
```

也可以直接传 URL 中的 `fid`，并指定来源：

```python
df = scraper.get_fund_nav("1efcf35e914e1b54", source=1, page_size=500)
```

## 基本信息用法

如果需要读取产品名称、备案编号、公司管理规模等详情页头部信息，使用 `FOF99Api.py` 中的封装：

```python
from FOF99Api import FOF99Api

api = FOF99Api()
info = api.get_fund_basic_info_from_id("https://mp.fof99.com/fund/view/1efcf35e914e1b54")
print(info)
```

返回示例：

```python
{
    "产品名称": "安子心夏多策略一号A类",
    "产品全称": "安子心夏多策略一号私募证券投资基金A类份额",
    "备案编号": "TY813A",
    "公司管理规模": "20-50亿元",
    "管理人": "深圳安子",
    "fid": "1efcf35e914e1b54",
    "company_id": 28936,
}
```

该方法调用的页面接口为：

```text
GET https://api.huofuniu.com/newgoapi/funds/analyze
```

## 命令行用法

```powershell
.\.venv\Scripts\python.exe examples\scrape_fund_nav.py https://mp.fof99.com/fund/view/1efcf35e914e1b54
```

输出内容包括：

- 基金基本信息：产品名称、产品全称、备案编号、公司管理规模、管理人等。
- 净值总行数。
- 写入的 CSV 路径：`examples/examples_fund_nav.csv`。
- 前 5 行净值样例。

默认自动选择净值来源。需要指定时可传：

```powershell
.\.venv\Scripts\python.exe examples\scrape_fund_nav.py 15b8aebd8e1d3706 --source 1
```

## 验证命令

```powershell
.\.venv\Scripts\python.exe -c "from scraper import FOF99WebScraper; df=FOF99WebScraper().get_fund_nav('1efcf35e914e1b54'); print(len(df)); print(df.head())"
```

验证基本信息：

```powershell
.\.venv\Scripts\python.exe -c "from FOF99Api import FOF99Api; print(FOF99Api().get_fund_basic_info_from_id('https://mp.fof99.com/fund/view/1efcf35e914e1b54'))"
```

当前已验证该基金返回 198 行，最新一行：

```text
date=2026-06-26
unit_nav=1.692
cumulative_nav=1.824
adjusted_nav=1.8659808
change_pct=0.1183432
```
