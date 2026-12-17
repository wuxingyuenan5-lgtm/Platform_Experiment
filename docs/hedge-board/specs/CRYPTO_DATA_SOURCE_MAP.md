# 加密看板数据源图

本文件保留加密研究的专项来源、聚合口径与交付选择；不维护产品范围、工程阶段或历史验收。通用规则见 [Research Data Contract](../../contracts/RESEARCH_DATA.md)，用户结果见 [对冲基金看板](../../product/modules/对冲基金看板.md)。

## Native 来源

| 主题 | 来源 | 说明 |
|---|---|---|
| BTC / ETH 现货、资金费率、未平仓量、永续基差 | Binance | 单一 Venue 观察，必须明确标识为 Binance 而非全市场 Aggregate。现货采用已收盘 UTC 日线；资金费率按 UTC 日汇总已公布的永续结算费率。未平仓量沿用 REST 日末小时快照，较早日期由 Binance Vision USDⓈ-M 日度 metrics 归档补齐，名义额以 USDT 展示。归档采用对应 23:00 UTC 的有效观测，重复同值合并，无法核验留空。 |
| 已接通的加密 Market Detail 历史 | 明确标注的公开来源 | 与当前值使用同一可追溯口径；总市值或市占率缺可靠历史时不可用。 |
| BTC / ETH 现货 ETF 资金流 | Farside UK（`/btc/`、`/eth/`；直连受上游 403 时经 Jina Reader 读取同一公开页面）+ 策略共享 Bybit 现货 UTC 日收盘价 | 后端日度抓取 Farside 美元流量并按同日 Bybit 收盘价换算为 BTC/ETH 币本位落库；保留原始美元流量；换算及图表价格复用策略共享现货库，不再由 ETF 生产器重复抓取或逐 ticker 存储价格。旧合约价格与币数不作为现货口径依据。BTC 使用 `crypto_etf_flow`，ETH 使用 `crypto_eth_etf_flow`；不是全市场资金流。价格源暂不可用时保留美元原值并在下一次刷新补换算，不以零值替代缺失。|
| BTC ATM IV 期限结构与历史 | Deribit | 使用 Deribit 原生期权链的 BTC ATM IV，另保留指数价及 DVOL。历史用同一日历窗口比较四档期限，未采集或没有合适到期日的区间保留缺口；可从同日归档的原生期权链和指数价补缺。 |
| BTC Seasonal Chart | TradingView，symbol=`BTCUSD` | “链上成本、周期与研究跟踪”中的轻量外部跳转按钮；点击后在新标签页打开 Seasonal Chart，数据与交互由 TradingView 页面负责，本地看板不挂载图表组件。 |
| BTC 分时累计波动与价格叠加（拥有数据集） | 策略研究共享 Bybit 高精度闭合成交 K 线（`BTCUSDT:linear:trade`） | 策略模块独占原始高精度行情归档；对冲看板后端从共享投影提取并采样为 15 分钟/1 小时/4 小时输出，按 UTC 亚洲/欧洲/美洲盘口计算带符号累计相对波动，并以每日首个美洲盘有效收盘价生成价格线。只持久化小型派生读模型，不重复存储原始行情；不与 Seasonal Chart 卡混用。 |

## 外部研究入口

| 主题 | 原始来源 | 交付原因 |
|---|---|---|
| BTC / ETH ETF 流量、企业财库周度流入 | SoSoValue | 原站维护证券流量与财库分类。 |
| 尚未接通的链上估值与资金流 | Checkonchain、Glassnode、CryptoQuant、Arkham、BGeometrics | 稳定币、URPD 与六档 BTC 地址分布已本地采集；其余未接通指标保留明确缺口。 |
| 多 Venue 衍生品、清算、期权与波动率 | CoinGlass、Deribit、Greeks.live、Bybit、OKX | 不将单一来源误标为聚合数据。 |
| 公开研究布局 | TradingView 及明确原始网页 | 仅新标签页跳转，不依赖用户登录态或私有模板。 |

## 口径与限制

- 聚合 funding、OI、basis 仅在 constituents、权重、时间和失败处理可验证时提供；否则按单 Venue 或外部入口呈现。
- 加密资产使用 7×24 日历；ETF、上市公司和跨资产比率按对应市场日历对齐。
- 理财信息属于加密研究的观察材料，不代表收益承诺、申购入口或交易授权。
- ETF、IV 和 DVOL 数据按各自来源的市场日历与时间戳展示；刷新失败保留上次有效数据并标记状态，不以零值替代缺失。
- BTC / ETH ETF 日流量卡位于“加密资金面”，默认展示后端日流量与参考价格；BTC、ETH 左轴均只显示现货价格，移除原流量刻度及右侧价格轴。每日流量柱保持独立视觉比例；价格图例支持显示/隐藏，切换历史窗口保留选择。已有价格按日期绘制，缺失处断线、孤立观测用点显示，披露当前窗口价格覆盖；图表下方复用策略模块的日期标签、概览线、双滑块和范围按钮，可切换近 90 日、近 1 年或全部历史；卡片不重复展示抓取日期与单位摘要，视图切换仅保留图标按钮；点击表格图标切换到最新日期倒序表格；BTC 的 30 日均线与各 ETF 细节继续作为卡片参考链接，ETH 保留 SoSoValue 参考入口。Greeks.live BTC Data Lab（含 BTC ATM IV 期限结构本地交互）位于“期权分析”，其参考网页链接保留。

## 本地公开数据补充

- 稳定币：DefiLlama `stablecoincharts/all`，汇总 `totalCirculatingUSD`，保留每日原值。
- 恐惧贪婪：Alternative.me 官方 API，0–100，页面紧邻数据注明来源。
- Deribit：BTC option book summary 的 Call/Put OI 与 Put/Call 比率自 2026-10-02 UTC 起积累。持仓图默认显示比率和 Binance BTC/USDT 日收盘价，Call/Put OI 可单独打开。期权分布按 UTC 日期选择原始快照。2026-10-02 至 10-21 的回补快照缺少同期指数价，到期图按看涨／看跌持仓汇总。
- BTC DVOL 主图读取独立生产端的完整 UTC 日收盘历史；按官方 OHLC 第五项取 close，逐页处理 continuation，排除未闭合当日，保留缺失值和原始响应。[Deribit 字段定义](https://docs.deribit.com/api-reference/market-data/public-get_volatility_index_data)。原小时历史接口同步修正 close 字段、分页及不必要的两位小数截断。
- 上市公司 BTC 持仓分布以 CoinStats 公司榜单为准，排除政府。持仓快照按来源更新日期保存，最近披露变动按披露日期存档。切换日前的历史余额使用 CoinStats 的上游 CoinGecko 逐公司历史接口，按实际返回日期保存，空缺留空。BitcoinTreasuries 保留为参考链接。Strategy 独立图保留官方披露历史，并用 CoinStats 快照接续来源切换后的变化。
- BTC 和 ETH 财库各用一张表展示公司持仓、每枚币的美元平均成本、最新披露增减及其日期。公司历史余额与披露变动在对应行内按日期展开。平均成本和变动采用 CoinStats 的已披露字段，缺失字段留空。
- Strategic ETH Reserve：只纳入 ACTIVE 实体，排除未审/停用记录；保留原始更新时间与 PUBLIC_REPORT / SELF_REPORTED / WALLET_TRACKING 标识。旧披露仍可 stale，抓取成功不代表所有实体当日披露。
- BGeometrics URPD：UTXO 最后移动价格分桶及 BTC 数量；这是链上价格分布，非已证实的投资者成本。生产端校验全部区间后发布，priceLower / priceUpper 原生数值边界贯穿 JSON、DuckDB 和 API；页面按价格比例绘制柱状图，保留键盘查看与数据表，缺失量不画作零。
- STRC：Yahoo 交易所日线价格，不冒充实时 ATM 发行额或收益率；最新交易日可能未收盘。
- 加密资金面先展示 BTC/ETH ETF 两图，随后是独立的 BTC 财库公司每周变动卡，再依次排列上市公司 BTC 持仓分布、ETH 储备分布、稳定币和 STRC 历史；Strategy 单公司 BTC 持仓与STRC同排。财库周变动参考 SoSoValue weekly-net-inflow，右上角提供放大与原页链接；通过可见前端提示框保存带日期及显示精度的总额、BTC数量、价格和公司明细，并保留裁剪到图表面板的快照。不调用原站API，不用公司余额差额或柱高推算。2026-10-25已通过前端逐周回填当前图中全部93周（2025-01-13至2026-10-19）、316条公司周记录，共29个公司名；2026-05-04源站BTC数量为空，仍为NULL。历史提示框单独留原文，不伪造逐点截图；最新快照只含图表区域。STRC ATM 保留为股价卡的参考入口。
- Coinbase/Binance 日线溢价：闭合 UTC 日线精确日期相交，并用 Coinbase USDT/USD 调整计价币，公式和输入版本由生产端保留。
- 保证金借贷：Bybit USDT 公开 VIP 0 小时费率；非用户账户实际成本。Binance 资金费率单独接入原有历史组，不冒充全市场聚合。
- 加密明细参与度：BTC/ETH/SOL/BNB/XRP/DOGE/HYPE 固定观察池，排除 UTC 当前日期，用同日且历史足够的币种计算高于 20/50/200 日均线的比例；覆盖数与日期同步展示。HYPE 来源缺失时保留 6/7 partial，不用同名代币替换，也不混入上市公司或 ETF。

财库周净流入已接入前端提示框采集与本地修订存储，但多周自动积累尚待运行；全市场合约 OI/清算热力、CoinGlass CDRI、STRC ATM 实际发行尚未形成可靠的本地数据链；这些缺口与文章、作者、Seasonal Chart 等明确外部研究工具分开对待。

- BTC 地址分布：使用 BGeometrics 公开 HTML 日报的六档 Today 地址数，保留原始余额分桶、报表日期和未指定时区；核对分桶合计与 Total，地址不等于人数/实体。原报表历史变化列合计不一致，未纳入；本地历史从接入日积累。

- Bitcoin 减半周期：Blockchain.com 跨交易所日度 USD 市场均价，保存未抽样历史与四次减半日=100 的派生序列；按 2012-11-28 / 2016-07-09 / 2020-05-11 / 2024-04-20 UTC 日期归一。来源：[市场价格方法](https://www.blockchain.com/explorer/charts/market-price)、[区块 210000](https://www.blockchain.com/explorer/blocks/btc/210000)、[420000](https://www.blockchain.com/explorer/blocks/btc/420000)、[630000](https://www.blockchain.com/explorer/blocks/btc/630000)、[840000](https://www.blockchain.com/explorer/blocks/btc/840000)。排除未闭合 UTC 当日，零报价作缺失；周期截止下一次减半前一日，无插值、无后续预测。页面按距减半日的天数对齐，可切换范围、对数/线性及查看对应日期。
- 减半图展示参考 CoinGlass 的多周期叠线与顶部图例，默认展示完整周期，支持显隐且至少保留一条；价格指数仍以减半日=100，累计涨跌另列。参考站包含首次减半前的 Epoch 1，本地没有相应可验证基准，仍只展示四次已落库的减半周期。
- 未接通的 CDRI、全市场 OI/清算、ATM 发行及交易所链上资金流卡片明确显示缺口，保留参考入口。

- BTC ETF 折溢价覆盖 IBIT、BITB、HODL。IBIT：从 iShares 产品页公开图表取得逐日序列，并与页面最新日期/数值核对；沿用发行方展示的小数精度，原始高精度字段和页面保留在归档。真实历史目前从 2025-01-02 开始，未补造更早记录；当前日以后不发布。该指标为收盘价相对 NAV 的百分比，NAV 的比特币定价窗口与收盘时点不同，不能当作无风险套利空间或全市场 ETF 聚合。

- BITB：Bitwise 公开产品页 premiumDiscount 图表；采用折溢价自身日期，比例与百分数交叉核对。HODL：VanEck 官方 historical-prices XLSX 的 `% Premium/Discount`，保留公布百分数，不以舍入后的 NAV/价格重算；排除上市前及空成交量日期，保留源站零成交量日期。三只基金独立展示，不合成全市场值。默认显示 IBIT 折溢价，BITB 与 HODL 可通过图例开启。黑色 BTC 价格线使用现有 Binance BTC/USDT 现货日线，右轴单位为 USDT。
- Gamma：同卡切换 Deribit BTC 和 IBIT。Deribit 近期快照在六小时任务开头采集并发布，Tardis 月初快照可按 UTC 日期选择，使用同一远期 Gamma 模型。IBIT 默认显示通过本地 CSV 导入的 FlowMonkey 美股交易日日终净 Gamma，另可切换 Cboe 逐合约归档，最后归档为 2026-11-17 UTC。
- Tardis Deribit：用每月 1 日 12:00 UTC 前的实际行情回放补充 BTC 期权分布、Gamma、四档 ATM IV、Call／Put OI 和 Put／Call OI 比率。IV 和持仓曲线在同一个时间轴用圆点显示月初实际观测，日度缺口断线。ByKaranteli 的公开 Git 归档补充 2026-08-06 至 09-10 的 Deribit 日度看涨、看跌 OI 及其比率，同日优先用已有的原生观测。
- BTC 地址分档持仓从 Bitview 全链数据按 UTC 周日取样，自 2009-01-04 起覆盖六档 BTC 持有量。ChainQuery 数据可以独立切换查看。


- 离岸人民币与 OKX 买U价：USD/CNH 复用宏观已有 TradingView 日线归档和 Yahoo Finance 日度更新；USDT/CNY 读取 [OKX公开人民币广告](https://www.okx.com/zh-hans/p2p-markets/cny/buy-usdt)及其公开 books 接口，不使用账户、订单或交易权限。1万元CNY档位、全部支付方式，最低5个有效卖出广告的中位价作为用户买U价，最高5个有效买入广告的中位价作为用户卖U价；资格不足不发布替代价。原始广告响应逐次保留，日度最新快照写入既有数据库；前史无法验证，不补造。图中展示离岸人民币与买U价，卖U价继续采集和入库。方向、筛选、失败和时效规则见研究数据合同。
