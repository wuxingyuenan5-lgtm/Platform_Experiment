<template>
  <PageWrapper title="AI当日复盘">
    <main class="page">
      <section class="hero">
        <div>
          <p v-if="tradeDate" class="eyebrow">A 股交易日 · {{ tradeDate }}</p>
          <p v-if="emotion?.tradeDate && emotion.tradeDate !== tradeDate" class="warn">
            涨跌停与连板截至 {{ emotion.tradeDate }}，当日股票池待更新
          </p>
          <p v-if="!loaded">更新行情后，可对照股市宽度、跨资产走势和近期事件生成复盘。</p>
          <p v-else
            >{{ indices.length }} 个指数 · {{ assetRows.length }} 项跨资产行情 ·
            {{ events.length }} 个近期事件</p
          >
        </div>
        <div class="actions">
          <button class="quiet" :disabled="loading || aiLoading" @click="load">{{
            loading ? '更新中…' : '更新数据'
          }}</button>
          <button v-if="aiLoading" class="danger" @click="cancelAi">停止生成</button>
          <button v-else class="primary" :disabled="!hasFacts || loading" @click="runAiReview"
            >生成 AI 复盘</button
          >
          <small v-if="!aiLoading && !hasFacts" role="status">{{
            loading
              ? '正在读取研究数据…'
              : loaded
              ? '没有可用的复盘数据，请重试更新。'
              : '请先更新数据'
          }}</small>
        </div>
      </section>
      <ResearchRecords ref="records" kind="daily" />
      <section class="card focus">
        <label
          >本次研究重点<input
            v-model.trim="question"
            :disabled="aiLoading"
            maxlength="500"
            placeholder="可选，补充想验证的假设或关注的市场"
        /></label>
        <div class="actions">
          <button
            v-for="item in prompts"
            :key="item"
            :disabled="aiLoading"
            class="quiet"
            @click="question = item"
            >{{ item }}</button
          >
        </div>
        <label v-if="previousReview && !loading" class="compare"
          ><input v-model="includePrevious" type="checkbox" :disabled="aiLoading" />带入
          {{ previousReview.date }} 已复核观点摘录</label
        >
        <p v-if="missing && !loading" class="warn" role="status">{{ missing }}</p>
        <p v-if="loaded && !loading && !hasFacts" class="error-text"
          >当前没有可供分析的底稿，请重新更新数据。</p
        >
      </section>
      <section v-if="loading" class="notice" role="status">正在读取各市场的数据与来源…</section>
      <template v-else-if="loaded">
        <section v-if="aiLoading || aiError || aiResult" class="card ai-card">
          <header
            ><div
              ><h3>AI 复盘结论</h3><p v-if="asked">{{ asked }}</p></div
            >
            <span class="inference-tag">{{ aiLoading ? '生成中…' : '推断 · 待复核' }}</span></header
          >
          <p v-if="aiError" role="alert" class="error-text"
            >{{ aiError }} <RouterLink to="/financial-ai/ai-connection">查看 AI 接入</RouterLink></p
          >
          <p v-else-if="aiLoading" role="status"
            >正在整理证据和反方观点，已生成 {{ aiResult.length }} 字。</p
          >
          <div v-else ref="reportContent">
            <DailyReviewReport v-if="reviewObject" :report="reviewObject" />
            <pre v-else>{{ aiResult }}</pre>
          </div>
          <div v-if="aiResult && !aiLoading && !aiError" class="actions">
            <button class="primary" @click="saveReview">保存研究记录</button>
            <button class="quiet" @click="downloadMarkdown">下载 MD</button>
            <button class="quiet" @click="downloadHtml">下载 HTML</button>
            <button class="quiet" @click="printPdf">打印 / PDF</button>
          </div>
        </section>
        <nav class="view-tabs"
          ><button
            v-for="item in views"
            :key="item.key"
            :class="{ active: view === item.key }"
            @click="view = item.key"
            >{{ item.name }}</button
          ></nav
        >
        <section v-if="breadth || emotion" class="metric-grid"
          ><article
            ><span>市场宽度</span><strong>{{ breadth?.breadthState || '待确认' }}</strong
            ><small>上涨 {{ breadth?.up ?? '—' }} / 下跌 {{ breadth?.down ?? '—' }}</small></article
          ><article
            ><span>短线情绪</span><strong>{{ breadth?.speculationState || '待确认' }}</strong
            ><small
              >涨停 {{ emotion?.limitUpCount ?? '—' }} · 跌停
              {{ emotion?.limitDownCount ?? '—' }}</small
            ></article
          ><article
            ><span>封板率</span><strong>{{ pct(emotion?.sealRatePct, false) }}</strong
            ><small>炸板 {{ emotion?.brokenBoardCount ?? '—' }} 只</small></article
          ><article
            ><span>连板高度</span><strong>{{ emotion?.highestBoardCount ?? '—' }} 板</strong
            ><small>连板股 {{ emotion?.consecutiveBoardCount ?? '—' }} 只</small></article
          ></section
        >
        <section v-if="assetRows.length" class="card">
          <header
            ><div><p class="eyebrow">CROSS-ASSET TAPE</p><h3>海内外大类资产总览</h3></div
            ><span class="fact-tag">平台数据</span></header
          ><div class="asset-grid"
            ><article v-for="item in assetRows" :key="item.key"
              ><small
                >{{ item.group }} · {{ item.date || '日期缺失' }}
                {{ item.status === 'stale' ? '· 已过期' : '' }}</small
              ><b>{{ item.label }}</b
              ><strong
                >{{ formatAssetValue(item.close)
                }}{{
                  item.unit === 'percent' ? '%' : item.currency ? ' ' + item.currency : ''
                }}</strong
              ><em :title="item.source"
                >{{ item.kind === 'intraday' ? '盘中' : '日变动' }}
                {{
                  knownNumber(item.change1d)
                    ? (Number(item.change1d) > 0 ? '+' : '') +
                      Number(item.change1d).toFixed(2) +
                      item.changeUnit
                    : '—'
                }}
                · {{ item.source }}</em
              ></article
            ></div
          ></section
        >
        <section v-if="view !== 'research' && dashboard" class="card brief"
          ><header
            ><div><p class="eyebrow">90 SECOND BRIEF</p><h3>90 秒摘要</h3></div
            ><span class="fact-tag">事实</span></header
          ><p>{{ quickBrief }}</p
          ><div class="index-strip"
            ><article v-for="item in indices" :key="item.code"
              ><b>{{ item.name }}</b
              ><strong
                :class="
                  knownNumber(item.return1dPct)
                    ? Number(item.return1dPct) > 0
                      ? 'up'
                      : Number(item.return1dPct) < 0
                      ? 'down'
                      : ''
                    : ''
                "
                >{{ pct(item.return1dPct) }}</strong
              ><small
                >{{ item.close ?? '—' }} · {{ item.observationDate || '日期缺失' }}</small
              ></article
            ></div
          ></section
        >
        <section v-if="view !== 'overview' && previousReview" class="card">
          <header
            ><h3>上次复核 · {{ previousReview.date }}</h3
            ><span class="inference-tag">历史研究</span></header
          >
          <p>{{ previousText }}</p>
        </section>
        <section v-if="view !== 'overview' && dashboard" class="two-column">
          <article class="card"
            ><header
              ><div><p class="eyebrow">MARKET STRUCTURE</p><h3>中国市场结构</h3></div
              ><span class="fact-tag">事实</span></header
            ><ul class="rank"
              ><li v-for="item in topIndustries" :key="item.swL2Code"
                ><b>{{ item.swL2Name }}</b
                ><span>{{ pct(item.returnPct) }}</span
                ><small>{{ amount(item.turnoverYuan) }}</small></li
              ></ul
            ></article
          >
          <article class="card"
            ><header
              ><div><p class="eyebrow">MAIN LINES</p><h3>主线与情绪龙头</h3></div
              ><span class="inference-tag">观察</span></header
            ><ul class="leaders"
              ><li v-for="item in leaders" :key="item.securityCode"
                ><b>{{ item.securityName }}</b
                ><span>{{ item.boardCount }}板</span><small>{{ item.securityCode }}</small></li
              ><li v-if="!leaders.length">暂无连续涨停龙头数据</li></ul
            ><p class="note"
              >成交领先不等于趋势确认，需结合持续性、资金回流和次日承接验证。</p
            ></article
          >
        </section>
        <section v-if="view !== 'overview' && dashboard" class="card"
          ><header
            ><div><p class="eyebrow">CAPITAL & INDUSTRY</p><h3>资金与行业追踪</h3></div
            ><span class="fact-tag">事实</span></header
          ><div class="industry-grid"
            ><article v-for="item in thresholdStocks" :key="item.securityCode"
              ><b>{{ item.securityName }}</b
              ><span>{{ item.swL2Name }}</span
              ><strong>{{ amount(item.turnoverYuan) }}</strong
              ><small>{{ pct(item.returnPct) }}</small></article
            ><p v-if="!thresholdStocks.length">暂无超过平台阈值的活跃个股。</p></div
          ></section
        >

        <section class="two-column"
          ><article class="card"
            ><header
              ><div><p class="eyebrow">NEXT SESSION</p><h3>下一交易日观察问题</h3></div
              ><span class="verify-tag">验证</span></header
            ><ol class="checklist"
              ><li>成交领先行业能否保持前列，还是仅为单日脉冲。</li
              ><li>涨停、炸板与晋级率是否同步改善。</li
              ><li>指数涨跌与市场宽度是否继续同向。</li
              ><li>高成交个股能否出现缩量承接或资金回流。</li></ol
            ></article
          ><article class="card"
            ><header
              ><div><p class="eyebrow">SOURCES</p><h3>数据来源与状态</h3></div></header
            ><ul class="sources"
              ><li v-for="item in sources" :key="item.name"
                ><b>{{ item.name }}</b
                ><span :class="item.ok ? 'ok' : 'warn'">{{ item.status }}</span
                ><small>{{ item.source }} · {{ item.date || '日期缺失' }}</small></li
              ></ul
            ></article
          ></section
        >
        <section class="card"
          ><header
            ><div><p class="eyebrow">EVENT CALENDAR</p><h3>Polymarket · 未来 7 天到期</h3></div
            ><span class="verify-tag">验证</span></header
          ><div class="event-grid"
            ><article v-for="item in events" :key="item.id"
              ><b>{{ item.label }}</b
              ><strong>{{ Number(item.probability).toFixed(1) }}%</strong
              ><small>{{ beijingTime(item.expiryAt) }} 到期</small
              ><a v-if="item.sourceUrl" :href="item.sourceUrl" target="_blank" rel="noreferrer"
                >原题 ↗</a
              ></article
            ><p v-if="!events.length">本次底稿中没有可用的七日内到期事件。</p></div
          ></section
        >
      </template>
    </main>
  </PageWrapper>
</template>
<script setup lang="ts">
  import { computed, onBeforeUnmount, ref } from 'vue';
  import { PageWrapper } from '@/components/Page';
  import {
    getAShareDashboard,
    getMarketDetail,
    getMacroExpectations,
    type AShareDashboardResponse,
    type MacroExpectationEvent,
  } from '@/api/hedgeResearch';
  import { streamFinancialAi } from '@/api/financialAi';
  import DailyReviewReport, { type DailyReviewPayload } from './components/DailyReviewReport.vue';
  import ResearchRecords from './components/ResearchRecords.vue';
  import { series, reviewAssets, knownNumber, upcomingEvents, eventFacts } from './researchInput';

  const dashboard = ref<AShareDashboardResponse | null>(null),
    loading = ref(false),
    loaded = ref(false),
    aiLoading = ref(false),
    aiResult = ref(''),
    aiError = ref(''),
    view = ref('all');
  const events = ref<MacroExpectationEvent[]>([]);
  const assetRows = ref<ReturnType<typeof reviewAssets>>([]);
  const records = ref<InstanceType<typeof ResearchRecords>>();
  const question = ref(''),
    asked = ref(''),
    includePrevious = ref(false);
  const reportContent = ref<HTMLElement>();
  const prompts = [
    '哪些市场信号相互矛盾？',
    '什么证据会推翻当前主线？',
    '推演利率上行和下行两种情景',
  ];
  const sources = ref<
    Array<{ name: string; source: string; status: string; ok: boolean; date?: string }>
  >([]);
  const missing = computed(() =>
    sources.value
      .filter((item) => !item.ok)
      .map((item) => item.name + ' · ' + item.status)
      .join('，'),
  );
  const hasFacts = computed(
    () =>
      !!(
        breadth.value ||
        emotion.value ||
        indices.value.length ||
        topIndustries.value.length ||
        assetRows.value.length ||
        events.value.length
      ),
  );
  let controller: AbortController | null = null;
  const views = [
    { key: 'all', name: '完整复盘' },
    { key: 'overview', name: '管理层摘要' },
    { key: 'research', name: '研究视图' },
  ];
  const breadth = computed(() => dashboard.value?.breadth.data),
    emotion = computed(() => dashboard.value?.emotion.data),
    indices = computed(() => dashboard.value?.marketDetail.data || []),
    topIndustries = computed(() => dashboard.value?.shenwan.data?.sw2Top.slice(0, 8) || []),
    leaders = computed(() => dashboard.value?.emotion.data?.leaders.slice(0, 8) || []),
    thresholdStocks = computed(
      () => dashboard.value?.shenwan.data?.threshold.stocks.slice(0, 12) || [],
    ),
    tradeDate = computed(
      () =>
        breadth.value?.tradeDate ||
        emotion.value?.tradeDate ||
        indices.value.find((i) => i.observationDate)?.observationDate ||
        '',
    );
  const formatAssetValue = (value: unknown) => {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return String(value ?? '—');
    if (Math.abs(numeric) >= 1_000_000_000) return `${(numeric / 1_000_000_000).toFixed(2)}B`;
    if (Math.abs(numeric) >= 1_000_000) return `${(numeric / 1_000_000).toFixed(2)}M`;
    if (Math.abs(numeric) >= 1_000)
      return numeric.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
    return numeric.toLocaleString('zh-CN', { maximumFractionDigits: 4 });
  };
  const reviewObject = computed<DailyReviewPayload | null>(() => {
    if (aiLoading.value || !aiResult.value.trim()) return null;
    try {
      const clean = aiResult.value
        .trim()
        .replace(/^```(?:json)?\s*/i, '')
        .replace(/\s*```$/, '');
      const jsonStart = clean.indexOf('{');
      const jsonEnd = clean.lastIndexOf('}');
      if (jsonStart < 0 || jsonEnd <= jsonStart) return null;
      const parsed = JSON.parse(clean.slice(jsonStart, jsonEnd + 1)) as DailyReviewPayload;
      const groups = [
        parsed.summary?.overnight_changes,
        parsed.summary?.china_changes,
        parsed.summary?.priorities,
        parsed.assets_review?.items,
        parsed.china_market?.switch,
        parsed.mainlines?.items,
        parsed.today_validation?.rows,
        parsed.tomorrow_validation?.items,
        parsed.previous_review?.rows,
        parsed.funding_industry?.items,
        parsed.tracking?.rows,
        parsed.events?.rows,
      ];
      if (
        groups.some(
          (rows) =>
            rows != null &&
            (!Array.isArray(rows) || rows.some((item) => !item || typeof item !== 'object')),
        )
      )
        return null;
      return parsed.report_meta || parsed.summary ? parsed : null;
    } catch {
      return null;
    }
  });
  const quickBrief = computed(
    () =>
      `当日市场呈“${breadth.value?.breadthState || '待确认'}”格局，上涨 ${
        breadth.value?.up ?? '—'
      } 家、下跌 ${breadth.value?.down ?? '—'} 家；短线情绪为“${
        breadth.value?.speculationState || '待确认'
      }”。${emotion.value?.tradeDate || '日期待核'} 涨停 ${
        emotion.value?.limitUpCount ?? '—'
      } 家、跌停 ${emotion.value?.limitDownCount ?? '—'} 家，连板高度 ${
        emotion.value?.highestBoardCount ?? '—'
      } 板。成交额领先方向为 ${
        topIndustries.value
          .slice(0, 3)
          .map((i) => i.swL2Name)
          .join('、') || '待确认'
      }。`,
  );
  const previousReview = computed(() =>
    tradeDate.value ? records.value?.previous(tradeDate.value) : undefined,
  );
  const previousText = computed(
    () => previousReview.value?.text.replace(/\s+/g, ' ').slice(0, 600) || '',
  );
  const pct = (v: unknown, signed = true) =>
    knownNumber(v) ? `${signed && Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` : '—';
  const amount = (v: unknown) => (knownNumber(v) ? `${(Number(v) / 1e8).toFixed(1)}亿元` : '—');
  function beijingTime(value?: string | null) {
    if (!value || !Number.isFinite(Date.parse(value))) return '';
    return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false });
  }
  const statusLabels: Record<string, string> = {
    ready: '可用',
    partial: '部分可用',
    degraded: '降级',
    stale: '已过期',
    no_data: '无数据',
    error: '读取失败',
    not_configured: '未配置',
  };
  async function load() {
    if (loading.value || aiLoading.value) return;
    loading.value = true;
    aiResult.value = aiError.value = '';
    includePrevious.value = false;
    try {
      const [market, macro, ...feeds] = await Promise.allSettled([
        getAShareDashboard(),
        getMacroExpectations(),
        ...series.map((s) => getMarketDetail(s.market)),
      ] as const);
      const board = market.status === 'fulfilled' ? market.value : null;
      dashboard.value = board;
      const rows: typeof sources.value = [];
      if (board) {
        for (const [key, name] of [
          ['marketDetail', '指数行情'],
          ['breadth', '市场宽度'],
          ['shenwan', '申万行业'],
          ['emotion', '短线情绪'],
        ] as const) {
          const { meta, data } = board[key];
          const status = data == null ? 'no_data' : meta.isStale ? 'stale' : meta.status;
          rows.push({
            name,
            source: meta.source,
            status: statusLabels[status] || status,
            ok: status === 'ready',
            date: beijingTime(meta.sourceTimestamp),
          });
        }
      } else rows.push({ name: 'A 股', source: '市场看板', status: '读取失败', ok: false });
      assetRows.value = feeds.flatMap((feed, index) => {
        const config = series[index];
        const data = feed.status === 'fulfilled' ? feed.value : null;
        const items = data ? reviewAssets(data, config) : [];
        const status = !data
          ? 'error'
          : !items.length
          ? 'no_data'
          : items.some((i) => i.status === 'stale')
          ? 'stale'
          : items.length < config.ids.length || items.some((i) => i.status !== 'ready' || !i.date)
          ? 'partial'
          : 'ready';
        const dates = items
          .map((i) => i.date)
          .filter(Boolean)
          .sort();
        rows.push({
          name: config.name,
          source: `行情明细 · ${items.length}/${config.ids.length} 项`,
          status: statusLabels[status],
          ok: status === 'ready',
          date: [...new Set([dates[0], dates.at(-1)])].join(' 至 '),
        });
        return items;
      });
      const forecast = macro.status === 'fulfilled' ? macro.value : null;
      events.value = upcomingEvents(forecast?.events || [], Date.now());
      rows.push({
        name: '事件概率',
        source: 'Polymarket',
        status: statusLabels[forecast?.status || 'error'],
        ok: forecast?.status === 'ready',
        date: beijingTime(forecast?.updatedAt),
      });
      sources.value = rows;
      loaded.value = true;
    } finally {
      loading.value = false;
    }
  }
  async function runAiReview() {
    if (!hasFacts.value || aiLoading.value || loading.value) return;
    controller = new AbortController();
    aiLoading.value = true;
    aiResult.value = aiError.value = '';
    asked.value = question.value;
    const mood = emotion.value;
    try {
      await streamFinancialAi(
        `生成中文当日复盘，只返回 JSON，不要 Markdown 围栏。区分事实、推断和待验证，不给买卖建议。按来源标注实际日期，禁止假设跨市场同步收盘。不得补造数字或事件。研究重点：${
          asked.value || '跨市场验证与反证'
        }。结构为
{"report_meta":{"report_name":"AI 当日复盘","report_date":"YYYY-MM-DD","report_cutoff":"数据截止时点","china_market_date":"中国市场日期","headline":"一句话判断"},"summary":{"kicker":"摘要标签","overnight_title":"全球与隔夜变化","overnight_changes":[{"title":"变化标题","text":"事实与含义"}],"china_title":"中国市场结构变化","china_changes":[{"title":"变化标题","text":"事实与含义"}],"priority_card":{"label":"明天最高优先级","title":"核心问题","note":"核心验证信号"},"priorities":[{"head":"优先项","text":"说明"}]},"assets_review":{"kicker":"跨资产验证","items":[{"asset":"资产","move":"走势数字","meaning":"谨慎解释"}]},"china_market":{"title":"今日中国市场","kicker":"结构验证","priority":"今天真正重要的事","warning":"口径或数据风险","switch":[{"label":"结构维度","metric":"今日状态","cls":"up/down/flat","note":"变化说明"}],"breadth":{"title":"市场宽度","up":"上涨数","down":"下跌数","up_pct":null,"down_pct":null,"note":"口径"},"industry":{"title":"申万行业宽度","up":"上涨行业数","down":"下跌行业数","up_pct":null,"down_pct":null,"note":"口径"}},"mainlines":{"kicker":"证据链","items":[{"tags":["事实/推断/待验证"],"title":"主线","paras":["主线推演"],"evidence":"证据与分歧","validation":"明日继续验证"}]},"today_validation":{"kicker":"下一交易日","rows":[{"subject":"观察对象","question":"今天留下的问题","look":"明天看什么","meaning":"判断含义"}]},"previous_review":{"kicker":"历史对照","rows":[{"judgment":"原判断","facts":"新增事实","state":"兑现/部分兑现/未兑现/无法判断","adjust":"框架调整"}]},"funding_industry":{"kicker":"资金与产业","items":[{"label":"项目","metric":"核心数字","cls":"up/down/flat","note":"数据点评"}]},"tracking":{"kicker":"跟踪框架","rows":[{"topic":"主题","judgment":"当前判断","support":"支持证据","counter":"反方证据","next":"下一验证","falsify":"证伪条件","period":"周期"}]},"events":{"kicker":"未来7天","rows":[{"time":"北京时间","event":"事件","markets":"影响市场","var":"验证变量"}]},"sources":["数据源及口径"]}。主线最多3条。数据缺失要说明，禁止用零代替，用 null 或空数组。只将输入的到期事件列为未来7天，历史摘录仅用于验证。`,
        {
          tradeDate: tradeDate.value || null,
          sources: sources.value,
          breadth: breadth.value,
          indices: indices.value.map(({ name, close, return1dPct, observationDate }) => ({
            name,
            close,
            return1dPct,
            observationDate,
          })),
          emotion: mood && {
            tradeDate: mood.tradeDate,
            limitUp: mood.limitUpCount,
            limitDown: mood.limitDownCount,
            broken: mood.brokenBoardCount,
            highestBoard: mood.highestBoardCount,
            sealRatePct: mood.sealRatePct,
            leaders: leaders.value,
          },
          topIndustries: topIndustries.value,
          activeStocks: thresholdStocks.value,
          crossAssets: assetRows.value,
          events: events.value.map(eventFacts),
          previousReview:
            includePrevious.value && previousReview.value
              ? { date: previousReview.value.date, excerpt: previousText.value }
              : undefined,
        },
        (t) => (aiResult.value += t),
        controller.signal,
      );
    } catch (e) {
      aiResult.value = '';
      aiError.value = controller.signal.aborted
        ? '已停止生成。'
        : e instanceof Error
        ? e.message
        : 'AI 复盘失败';
    } finally {
      aiLoading.value = false;
      controller = null;
    }
  }
  function cancelAi() {
    controller?.abort();
  }
  onBeforeUnmount(cancelAi);
  const reportTitle = computed(() => `${tradeDate.value || '跨市场'} 市场复盘`);
  const sourceText = computed(() =>
    sources.value
      .map((i) => [i.name, i.status, i.source, i.date].filter(Boolean).join(' · '))
      .join('\n'),
  );
  const bodyText = () => reportContent.value?.innerText.trim() || aiResult.value;
  function markdown() {
    const tape = assetRows.value
      .map((i) => [i.label, i.close, i.currency || i.unit, i.date, i.source].join(' · '))
      .join('\n');
    return [
      `# ${reportTitle.value}`,
      asked.value,
      `## AI 复盘 · 待复核\n${bodyText()}`,
      dashboard.value ? '## 市场摘要\n' + quickBrief.value : '',
      tape ? '## 跨资产行情\n' + tape : '',
      '## 数据来源\n' + sourceText.value,
    ]
      .filter(Boolean)
      .join('\n\n');
  }
  function saveReview() {
    if (!aiLoading.value && aiResult.value)
      records.value?.save({
        title: reportTitle.value,
        date: tradeDate.value,
        question: asked.value,
        text: bodyText(),
        sources: sourceText.value,
      });
  }
  function downloadMarkdown() {
    const url = URL.createObjectURL(
      new Blob([markdown()], { type: 'text/markdown;charset=utf-8' }),
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = `${reportTitle.value}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }
  function downloadHtml() {
    const escaped = markdown().replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>${reportTitle.value}</title><style>body{max-width:1080px;margin:40px auto;padding:0 24px;font:15px/1.7 system-ui;color:#17212f}pre{white-space:pre-wrap}h1{border-bottom:2px solid #2f6fed;padding-bottom:12px}</style><body><pre>${escaped}</pre></body></html>`;
    const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${reportTitle.value}.html`;
    anchor.click();
    URL.revokeObjectURL(url);
  }
  function printPdf() {
    window.print();
  }
</script>
<style scoped lang="less">
  .page {
    display: grid;
    gap: 14px;
    padding: 12px 4px 28px;
    color: #344054;
  }

  .hero,
  .card,
  .notice,
  .metric-grid article {
    border: 1px solid #dbe4ed;
    border-radius: 10px;
    background: #fff;
    box-shadow: 0 2px 8px rgb(15 23 42/5%);
  }

  .focus {
    display: grid;
    gap: 12px;
  }

  .focus label {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    font-weight: 600;
    gap: 10px;
  }

  .focus input:not([type='checkbox']) {
    flex: 1 1 260px;
    min-width: 0;
    padding: 8px 10px;
    border: 1px solid var(--hair);
    border-radius: 6px;
    background: var(--paper);
    color: var(--ink);
    font-weight: 400;
  }

  .focus .compare {
    font-weight: 400;
  }

  .focus button {
    min-height: 30px;
    font-size: 13px;
  }

  .ai-card .actions {
    margin-top: 14px;
  }

  .sources li {
    grid-template-columns: 1fr auto !important;
  }

  .sources small {
    grid-column: 1/-1;
  }

  .page > * {
    min-width: 0;
  }

  button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    padding: 20px;
  }

  .eyebrow {
    margin: 0 0 4px;
    color: #758196;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.12em;
  }

  h2,
  h3 {
    margin: 0;
    color: #17212f;
  }

  p {
    color: #667085;
    line-height: 1.65;
  }

  .actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  button,
  .empty a {
    min-height: 36px;
    padding: 0 13px;
    border-radius: 7px;
    font-weight: 700;
  }

  .primary {
    border: 1px solid #2f6fed;
    background: #2f6fed;
    color: #fff;
  }

  .quiet {
    border: 1px solid #d5dee8;
    background: #fff;
    color: #526174;
  }

  .danger {
    border: 1px solid #e7b4b0;
    background: #fff5f4;
    color: #b42318;
  }

  .view-tabs {
    display: flex;
    width: max-content;
    padding: 5px;
    border: 1px solid #dbe4ed;
    border-radius: 9px;
    background: #f4f7fa;
    gap: 6px;
  }

  .view-tabs button {
    border: 0;
    background: transparent;
    color: #667085;
  }

  .view-tabs button.active {
    background: #fff;
    box-shadow: 0 1px 4px rgb(15 23 42/10%);
    color: #1f5cc4;
  }

  .metric-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
  }

  .metric-grid article {
    display: grid;
    gap: 6px;
    padding: 15px;
  }

  .metric-grid span,
  .metric-grid small {
    color: #667085;
  }

  .metric-grid strong {
    color: #17212f;
    font-size: 20px;
  }

  .card {
    padding: 18px;
  }

  .card header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .fact-tag,
  .inference-tag,
  .verify-tag {
    padding: 4px 8px;
    border-radius: 99px;
    font-size: 11px;
    font-weight: 800;
  }

  .fact-tag {
    background: #eaf8f3;
    color: #087a55;
  }

  .inference-tag {
    background: #eef5ff;
    color: #1f5cc4;
  }

  .verify-tag {
    background: #fff6dd;
    color: #8a6400;
  }

  .index-strip {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin-top: 14px;
  }

  .index-strip article {
    display: grid;
    padding: 11px;
    border-radius: 7px;
    background: #f7f9fc;
    gap: 4px;
  }

  .index-strip strong {
    font-size: 17px;
  }

  .up {
    color: #c0362c;
  }

  .down {
    color: #087a55;
  }

  .index-strip small {
    color: #758196;
  }

  .two-column {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }

  .rank,
  .leaders,
  .sources {
    margin: 12px 0 0;
    padding: 0;
    list-style: none;
  }

  .rank li,
  .leaders li,
  .sources li {
    display: grid;
    grid-template-columns: 1fr auto auto;
    gap: 12px;
    padding: 10px 0;
    border-bottom: 1px solid #edf0f3;
  }

  .rank small,
  .leaders small,
  .sources small {
    color: #758196;
  }

  .note {
    padding: 10px;
    border-left: 3px solid #f0b429;
    background: #fffaf0;
    font-size: 12px;
  }

  .industry-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 9px;
    margin-top: 14px;
  }

  .industry-grid article {
    display: grid;
    gap: 4px;
    padding: 11px;
    border: 1px solid #e4eaf0;
    border-radius: 7px;
    background: #fbfcfe;
  }

  .industry-grid span,
  .industry-grid small {
    color: #758196;
  }

  .asset-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 9px;
    margin-top: 14px;
  }

  .asset-grid article {
    display: grid;
    min-width: 0;
    gap: 4px;
    padding: 11px;
    border: 1px solid #e4eaf0;
    border-radius: 7px;
    background: #fbfcfe;
  }

  .asset-grid small,
  .asset-grid em {
    overflow: hidden;
    color: #758196;
    font-size: 11px;
    font-style: normal;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .asset-grid strong {
    color: #17212f;
    font-size: 17px;
  }

  .ai-card {
    border-left: 4px solid #2f6fed;
  }

  .ai-card pre {
    max-height: 620px;
    margin: 14px 0 0;
    overflow: auto;
    color: #344054;
    font: inherit;
    line-height: 1.75;
    white-space: pre-wrap;
  }

  .empty a {
    display: inline-flex;
    align-items: center;
    margin-top: 8px;
    border: 1px solid #2f6fed;
    color: #1f5cc4;
    text-decoration: none;
  }

  .checklist {
    margin: 12px 0 0;
    padding-left: 22px;
  }

  .checklist li {
    padding: 6px;
  }

  .event-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 9px;
    margin-top: 14px;
  }

  .event-grid article {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 6px;
    padding: 12px;
    border: 1px solid #e2e8ef;
    border-radius: 7px;
    background: #fbfcfe;
  }

  .event-grid article b {
    grid-column: 1/-1;
  }

  .event-grid strong {
    color: #1f5cc4;
    font-size: 18px;
  }

  .ok {
    color: #087a55;
  }

  .warn,
  .error-text,
  .error {
    color: #b42318;
  }

  .notice {
    padding: 14px 16px;
  }

  button:focus-visible,
  a:focus-visible {
    outline: 3px solid rgb(47 111 237/22%);
    outline-offset: 2px;
  }

  @media (max-width: 900px) {
    .hero {
      flex-direction: column;
      align-items: flex-start;
    }

    .metric-grid,
    .two-column,
    .asset-grid,
    .industry-grid,
    .index-strip,
    .event-grid {
      grid-template-columns: 1fr 1fr;
    }
  }

  @media (max-width: 560px) {
    .two-column,
    .industry-grid,
    .event-grid {
      grid-template-columns: 1fr;
    }

    .metric-grid,
    .asset-grid,
    .index-strip {
      grid-template-columns: repeat(auto-fit, minmax(138px, 1fr));
    }

    .asset-grid small,
    .asset-grid em {
      white-space: normal;
      overflow-wrap: anywhere;
    }

    .asset-grid strong {
      font-size: 15px;
    }

    .view-tabs {
      width: 100%;
      overflow: auto;
    }
  }

  @media print {
    .hero,
    .view-tabs,
    .metric-grid,
    .ai-card .actions,
    .card:not(.ai-card) {
      display: none;
    }

    .page,
    .ai-card {
      padding: 0;
      border: 0;
      box-shadow: none;
    }
  }
</style>
