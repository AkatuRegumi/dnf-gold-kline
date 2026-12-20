# DNF Gold Kline | 国服金币行情

非官方、开源的 **DNF 国服九个跨区**金币挂牌报价观察站。跨区独立保存历史，计划每个跨区每小时采样一次并展示真实挂牌报价的采样日 K / 周 K / 月 K。

**采集策略（2026-10-28）：在独立 GitHub Chrome 实测中，跨二页面渲染出 67 条有效 DOM 报价（17：4、40：33、44：30）。新版沿用原日程改用浏览器渲染读取；7881 的普通/批发混合暂不纳入正式K线，避免错把批发挂单作为零售可用库存。**

- GitHub Pages：<https://akaturegumi.github.io/dnf-gold-kline/>
- 数据来源：[游戏达人比价网](https://www.yxdr.com/bijiaqi/dnf/youxibi/kua2)，公开挂牌（并非真实成交价）。
- 跨区：跨一、跨二、跨三 A/B、跨四、跨五、跨六、跨七、跨八。完整 ID、链接在 `docs/data/regions.json` 中集中管理。
- 采集（2026-12-20优化）：保留 GitHub Actions 原有 UTC :07、:17、:27、:37、:47、:57 六个错峰定时机会，**任何一个成功触发都检查全部九跨区**，不再因某个分组任务漏执行而让另外六个跨区空等。每跨区每UTC小时最多访问一次正常成功报价；先检查已有快照，重复事件直接跳过。统一使用 GitHub Actions `queue: max` 串行积压队列（2026年5月支持），避免新任务顶掉旧 pending 任务。目标每跨区每天≥6～8条合格且分散的采样，**不是保证值，也不意味着每小时采六次**；GitHub `schedule` 本身仍可能漏触发。Cloudflare Workers `workflow_dispatch(region=all)` 模板仍保留，但默认关闭，未部署也不影响本方案。正式采集仍由 Playwright Chrome 渲染原网页DOM，不使用 OCR、不绕过平台接口、不依赖个人 Cookie。
- 网页 DOM 中的 7881 报价可能混合普通金币与批发金币，暂时仅作为带来源计数的 `rendered_observation` 另存；正式K线和库存深度只使用已核实的普通币平台 UU898、DD373、YXB321（若有挂单）。待有可靠的普通/批发 DOM 区分类字段后，才能把 7881 纳入正式价格。此口径比网页“全部展示价”保守，不等于全平台最高价。
- 线上浏览器无写入校验：`python -m collector.browser_collect --region kua2 --dry-run`。原接口采集器 `python -m collector.collect` 作为手工诊断保留，正式工作流不会同时运行两种抓取。
- 历史数据：`docs/data/kua1.json` 至 `docs/data/kua8.json`（包括 `kua3a`/`kua3b`）。原先跨二的三条快照原样迁移到 `kua2.json`。
- 采集状态：`docs/data/collection_status.json` 单独记录每个跨区最近一次采集成功或失败与原因；失败不覆盖原有报价，即使整组失败也尝试提交状态。
- 行情终端界面（2026-11-01）：参考天气战士的分层交互思路重新设计，但并非复制其代码。采用 **Apache ECharts 5.5.1** 图表（来自 jsDelivr CDN）、顶部九跨区行情条、左侧跨区榜、分时观察/日K/周K/月K、MA5/10/20、可拖拽缩放、最近30条真实采样流水和独立的挂单数/平台覆盖副图。
- 分时观察展示所有真实采样（合格绿色、低覆盖橙色），虚线只连接离散快照，不能视为连续成交记录；正式蜡烛图只使用合格样本，单次样本仅画独立点。左侧“涨跌幅”是**同一跨区相邻两次合格采样的挂牌比例变化**，不是24小时涨幅或实际成交价涨幅。
- 页面只读取已有 `docs/data/*.json`，点击更新只重新读取静态数据，不向YXDR发送请求。前端计算与跨区UI分别在 `docs/market-data.js` / `docs/terminal.js` / `docs/terminal.css`。CDN不可达时图表会显示加载错误，但报价和流水保持可见。
- 日K边界：**北京时间00:00至次日00:00**。OHLC 是当日**合格挂牌采样**的首笔、最高、最低、末笔，不是全天真实成交开收盘；悬停披露实际首末采样时间，如首笔不在00点所在小时则明确提醒。周/月按对应北京时间日历合并，不虚构缺失周期。GitHub Actions 定时可能延迟、漏执行，绝不把01点后的报价假称为零点开盘，也不插值或补造0点价格。
- 质量启发式：至少两个独立普通游戏币平台**实际贡献有效挂单**，且累计去重后的普通有效报价 ≥5 条记作 `usable`，不足时仍真实存档并标记 `partial`。正式 K 线和顶部价格卡片仅采用最近的合格快照（显示其时间）；最新 partial 只在独立的低覆盖观察区及九跨区概览中显示，绝不混入 K 线、正式价格或深度估算。不同跨区市场覆盖可能不同；**不能认为 usable 就是完整市场行情**。
- 7881 分类：同平台的 `yxb`（普通游戏币）与 `yxbpf`（批发游戏币）是两条独立请求；批发数据以 `wholesale_observation` 单独留存，不并入正式K线或大额深度，以免混用起购条件或重复库存。质量门槛按普通游戏币的独立平台数判定。
- 数据源诊断：每次采样保存各通道成功状态、有效挂单、毫秒级耗时、校验信息使用时长；失败记录有限的错误分类、原始调试信息的类型/长度及不可逆 SHA-256 短指纹（用于判断同一错误是否持续出现），**不存储调试原文、令牌、Cookie 或请求签名**。未知错误不再武断归为上游封锁；保存最近 40 次尝试摘要，不增加采集频率、不进行重试轰炸或访问限制规避。POST 使用同源 `Origin`、浏览器支持的 JSON 响应协商 `Accept`，并附加中文语言偏好；保留项目标识 User-Agent、不伪装浏览器。每轮只记录是否从上游正常获得 `u_client` Cookie 的布尔值，用来判断浏览器与纯 HTTP 客户端的会话差异；不会复制用户的 Cookie 或自行伪造客户端标识。
- 采样提频：2026-10-28 起计划从每跨区每天2次提升到每小时1次；单次只用 Chrome 正常打开每个跨区页面一次，不额外重试、不使用代理或个人Cookie。GitHub Actions 可能延误或漏调度，因此不是严格整点时间序列。若上游明确拒绝自动访问，应暂停而非绕过。采集健康仍可通过 `python -m tools.evaluate_sampling_health` 离线检查，但脚本既不会修改调度也不代表获得上游许可。
- 大额报价：页面展示公开挂单深度模型，假设可分拆下单，实际可能受限于卖家库存、手续费和数量限制。
- 没有账号密码、交易功能、实时成交量或虚构历史数据。

## 外部每小时调度（Cloudflare）

[查看分阶段部署与密钥配置步骤](cloudflare/README.md)。Worker 代码 `cloudflare/hourly-dispatch.mjs`，配置 `cloudflare/wrangler.jsonc`，默认 `DISPATCH_ENABLED=false`。**提交代码不会自动部署Worker，也不代表Cloudflare已开启。**

采集器每次进入一个跨区前检查这一跨区本UTC小时是否已有真实快照：已有则不打开游戏达人页面，也不写第二条。即使六个定时任务都运行，每跨区每小时也最多成功采一次；失败未形成行情时仍允许同小时重新尝试。所有快照保持真实 `observed_at`，不制造缺失小时的行情。

**可靠写入**：GitHub Actions 抓到的快照先保存在独立的 Runner 临时目录；提交时读取最新版 `origin/main`，由 `tools/merge_capture_staging.py` 根据初始快照校验历史、按真实时间追加新快照、遇到同小时已有远程记录时保留远程记录、独立合并最近40次诊断。最多重试三次远端非快进更新；不再 `git pull --rebase` 整份 JSON，避免抓取成功却丢在合并冲突中。测试 `tests/test_capture_reconciliation.py` 覆盖同小时重复、远程并发更新、诊断失败及原始历史不可变。

## 部署

GitHub Pages：在 Settings → Pages 中设为 `main` 分支下的 `/docs`。仓库启用 Actions，工作流需要 contents:write 以提交真实行情记录。仅采集脚本、写入合并工具或跨区配置更新时自动进行一次采样，平时每小时六个错峰定时机会；任意一次成功触发都检查九跨区，已有本小时快照的跨区直接跳过。GitHub定时并不保证准时或全触发；若仍严重漏触发，再启用独立外部定时器。

## 本地运行（Python 3.11+；浏览器采集需安装 Playwright）

```bash
python -m unittest discover -s tests -v
node --check docs/market-data.js
node --check docs/terminal.js
node tests/frontend_data_contract.js
node --test tests/cloudflare_dispatch.test.mjs
python -m pip install playwright
python -m collector.browser_collect --region kua2 --dry-run
python -m collector.browser_collect --region kua2
python -m collector.browser_collect --region scheduled
python -m collector.browser_collect --region all
python -m http.server 8000 -d docs
```

本地目录中的 `docs/data` 也是数据仓库。若一次采集中途失败，其他成功跨区仍可独立写入，已保存记录不会被覆盖。

## 前端依赖与验证

新版终端引用官方 Apache ECharts 5.5.1 发布包（Apache-2.0，CDN：`https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js`），不要求引入前端构建工具；如需完全离线部署，应自行按官方 Apache-2.0 条款将其安装到本地静态资源并改用本地引用。CI 使用只在内存中实现必要方法的 ECharts 测试替身，检查终端切换、K线数据和移动端布局；它并不等于验证 CDN 本身可达。

页面保持正式与观察两种价格口径：**主K线与大额挂牌深度仅采用有效合格快照**。副图是挂单数和独立平台数，不是成交量；不展示无法从源数据证实的买盘、交易量或买卖价差。

## 来源、许可和贡献

代码 MIT；**公开数据的使用授权与代码许可不同**，长期公开重发布前应确认上游条款。借鉴 [yunko1993/astrbot_plugin_dnf_gold](https://github.com/yunko1993/astrbot_plugin_dnf_gold)（MIT）的接口读取思路并保留致谢。网站只研究市场，既不提供游戏币交易，也不代表游戏官方或任何平台。若上游拒绝自动访问，应停止而非规避。

行情终端交互参考：[天气战士 / weather-fighter](https://github.com/lolikonnn/weather-fighter)，感谢其开源图表与部署经验。未直接复制其源代码及素材。

欢迎提交 Issues / PR：提高数据可靠性、更多独立数据源、历史行情、版本节点标注等。
