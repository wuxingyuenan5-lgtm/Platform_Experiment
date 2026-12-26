<template>
  <PageWrapper title="资讯雷达">
    <main class="page">
      <section class="hero"
        ><div
          ><p>{{
            loading
              ? '正在更新资讯…'
              : feedFailed
              ? generatedAt === '—'
                ? '赛道资讯读取失败'
                : '赛道资讯更新失败，上次汇总 · ' + generatedAt + '（北京时间）'
              : loaded
              ? '赛道汇总 · ' + generatedAt + '（北京时间）'
              : '点击刷新全部，读取公开资讯、事件概率和自选股动态。'
          }}</p></div
        ><div class="actions"
          ><button class="quiet" :disabled="loading || aiLoading" @click="loadAll(true)">{{
            loading ? '更新中…' : '刷新全部'
          }}</button
          ><button v-if="aiLoading" class="danger" @click="cancelAi">停止提炼</button
          ><button
            v-else
            class="primary"
            :disabled="loading || unavailable(tab) || !currentContext.length"
            @click="summarize"
            >提炼当前列表</button
          ><button
            v-if="tab === 'investment-news'"
            class="quiet"
            :disabled="
              aiLoading ||
              bulk.running ||
              loading ||
              feedFailed ||
              !industries.some((item) => item.items.length)
            "
            @click="summarizeAllIndustries"
            >{{
              bulk.running ? `提炼中 ${bulk.done}/${bulk.total}` : `全部赛道 · ${targetCount} 次`
            }}</button
          ></div
        ></section
      >
      <ResearchRecords ref="records" kind="news" />
      <nav class="main-tabs"
        ><button
          v-for="item in tabs"
          :key="item.key"
          :class="{ active: tab === item.key }"
          :disabled="aiLoading"
          @click="tab = item.key"
          >{{ item.name
          }}<small v-if="loaded && !loading">{{
            unavailable(item.key) ? '—' : item.count
          }}</small></button
        ></nav
      >
      <div v-if="loaded && tab !== 'investment-news'" class="filters">
        <input
          v-model.trim="search"
          type="search"
          :disabled="aiLoading"
          aria-label="搜索标题"
          placeholder="搜索标题、个股或来源"
        />
        <span v-if="currentContext.length > 80">AI 使用最近的 80 条记录</span>
      </div>
      <section v-if="error" class="notice error">{{ error }}</section>
      <section v-if="partialFailures.length" class="notice warning"
        >{{ partialFailures.length }} 个来源未能加载 ·
        {{ partialFailures.map((item) => item.source).join('、') }}。</section
      >
      <section v-if="aiLoading && !aiResult" class="notice" role="status">{{ progress }}</section>
      <section v-if="aiResult || aiError" class="card ai-summary"
        ><header
          ><div><p class="eyebrow">AI DIGEST</p><h3>AI 情报提炼（待复核）</h3></div
          ><button class="quiet" :disabled="aiLoading || !aiResult || !!aiError" @click="saveNote"
            >保存为研究笔记</button
          ></header
        ><p v-if="aiError" class="error">{{ aiError }}</p
        ><pre v-else>{{ aiResult }}</pre>
      </section>

      <section v-if="tab === 'events'" class="card"
        ><header
          ><div><p class="eyebrow">EVENT PROBABILITY</p><h3>关键事件概率</h3></div
          ><span>{{ macroStatus }}</span></header
        ><div class="event-grid"
          ><article v-for="item in visibleEvents" :key="item.id"
            ><span>{{ categoryName(item.category) }}</span
            ><b>{{ item.label }}</b
            ><strong>{{ Number(item.probability).toFixed(1) }}%</strong
            ><small
              >观察于 {{ formatDate(item.history.at(-1)?.observedAt) }} · 到期
              {{ formatDate(item.expiryAt) }}</small
            ><a
              v-if="safeUrl(item.sourceUrl)"
              :href="safeUrl(item.sourceUrl)"
              target="_blank"
              rel="noreferrer"
              >Polymarket ↗</a
            ></article
          ><p v-if="!visibleEvents.length" class="empty">{{
            loading
              ? '正在读取事件…'
              : unavailable(tab)
              ? '事件概率暂不可用。'
              : loaded
              ? '没有匹配的事件。'
              : '刷新后可查看关键事件。'
          }}</p></div
        ></section
      >

      <template v-else-if="tab === 'filings' || tab === 'stock-news'">
        <section class="filters"
          ><label
            >自选分组<select :disabled="aiLoading" v-model="groupFilter"
              ><option value="">全部分组</option
              ><option v-for="item in groups" :key="item" :value="item">{{ item }}</option></select
            ></label
          ><label
            >个股<select :disabled="aiLoading" v-model="stockFilter"
              ><option value="">全部个股</option
              ><option v-for="item in filteredWatchlist" :key="item.code" :value="item.code"
                >{{ item.name }} {{ item.code }}</option
              ></select
            ></label
          ><label
            >时间范围<select :disabled="aiLoading" v-model.number="days"
              ><option :value="1">近1日</option
              ><option :value="3">近3日</option
              ><option :value="7">近7日</option
              ><option :value="30">近30日</option
              ><option :value="0">全部日期</option></select
            ></label
          ><label v-if="tab === 'filings'" class="check"
            ><input
              v-model="earningsOnly"
              :disabled="aiLoading"
              type="checkbox"
            />仅财报/业绩</label
          ><button v-if="tab === 'filings'" class="quiet" @click="halfYearOpen = true"
            >半年报追踪</button
          ></section
        >
        <section class="card"
          ><header
            ><div
              ><p class="eyebrow">WATCHLIST FEED</p
              ><h3>{{ tab === 'filings' ? '自选股公告' : '自选股公开新闻' }}</h3></div
            ><span v-if="loaded && !loading && !unavailable(tab)"
              >{{ visibleWatchItems.length }} 条</span
            ></header
          ><a
            v-for="item in visibleWatchItems"
            :key="item.id"
            :href="safeUrl(item.url)"
            rel="noreferrer"
            :target="item.url ? '_blank' : undefined"
            class="feed-row"
            ><time>{{ formatDate(item.date) }}</time
            ><span>{{ item.stockName }} · {{ item.stockCode }}</span
            ><strong>{{ item.title }}</strong
            ><em>{{ item.source }}</em></a
          ><p v-if="!visibleWatchItems.length" class="empty">{{
            loading
              ? '正在读取自选股动态…'
              : unavailable(tab)
              ? '自选股数据暂不可用。'
              : loaded
              ? '暂无匹配动态，请检查筛选条件和 A 股自选股。'
              : '刷新后查看自选股动态。'
          }}</p></section
        >
      </template>

      <template v-else>
        <nav class="industry-tabs"
          ><button
            v-for="item in industries"
            :key="item.key"
            :class="{ active: item.key === industryKey }"
            :disabled="aiLoading"
            @click="industryKey = item.key"
            ><i :style="{ background: item.accent }"></i>{{ item.name
            }}<small v-if="loaded && !loading">{{ item.items.length }}</small></button
          ></nav
        >
        <section class="card"
          ><header
            ><div
              ><p class="eyebrow">INVESTMENT NEWS</p
              ><h3>{{ activeIndustry?.name || '公开资讯' }}</h3></div
            ><div class="industry-actions"
              ><span v-if="loaded && !loading"
                >{{ activeIndustry?.items.length || 0 }} 条 · 仅根据标题与来源提炼</span
              ><button
                class="quiet"
                :disabled="loading || aiLoading || !activeIndustry?.items.length"
                @click="summarizeIndustry(activeIndustry)"
                >{{
                  industryDigests[activeIndustry?.key || ''] ? '重新提炼' : '提炼本赛道'
                }}</button
              ></div
            ></header
          ><article v-if="industryDigests[activeIndustry?.key || '']" class="industry-digest"
            ><div
              ><p class="eyebrow">AI DIGEST</p><b>{{ activeIndustry?.name }} 近期要点</b></div
            ><button class="quiet" :disabled="aiLoading" @click="saveIndustryNote(activeIndustry)"
              >保存为研究笔记</button
            ><pre>{{ industryDigests[activeIndustry?.key || ''] }}</pre></article
          ><a
            v-for="item in activeIndustry?.items"
            :key="`${item.source}-${item.title}`"
            :href="safeUrl(item.url)"
            target="_blank"
            rel="noreferrer"
            class="feed-row"
            ><time>{{ formatDate(item.publishedAt) }}</time
            ><span>{{ item.source }}</span
            ><strong>{{ item.title }}</strong
            ><em>{{ safeUrl(item.url) ? '原文 ↗' : '缺少链接' }}</em></a
          ><p v-if="!activeIndustry?.items.length" class="empty">{{
            loading
              ? '正在汇总来源…'
              : feedFailed
              ? '赛道资讯暂不可用。'
              : loaded
              ? '该赛道暂无可用资讯。'
              : '刷新后可查看十二个赛道的公开资讯。'
          }}</p></section
        >
      </template>
      <div v-if="halfYearOpen" class="modal-mask" @click.self="halfYearOpen = false">
        <section class="half-year" role="dialog" aria-modal="true" aria-label="自选股半年报追踪">
          <header
            ><div><p class="eyebrow">HALF-YEAR TRACKER</p><h3>自选股半年报追踪</h3></div
            ><button class="quiet" @click="halfYearOpen = false">关闭</button></header
          >
          <nav class="half-year-tabs"
            ><button
              v-for="item in [1, 3, 7, 30]"
              :key="item"
              :class="{ active: halfYearDays === item }"
              @click="halfYearDays = item"
              >近 {{ item }} 日</button
            ></nav
          >
          <div class="half-year-groups"
            ><article
              ><h4>已披露</h4
              ><a
                v-for="item in halfYearDetails"
                :key="item.id"
                :href="safeUrl(item.url)"
                rel="noreferrer"
                target="_blank"
                ><b>{{ item.stockName }} · {{ item.stockCode }}</b
                ><span>{{ item.title }}</span
                ><small>{{ formatDate(item.date) }}</small
                ><dl v-if="item.financials"
                  ><div
                    ><dt>报告期</dt><dd>{{ item.financials.period || '—' }}</dd></div
                  ><div
                    ><dt>归母净利润</dt><dd>{{ item.financials.netProfit ?? '—' }}</dd></div
                  ><div
                    ><dt>同比</dt><dd>{{ item.financials.netProfitYoy ?? '—' }}</dd></div
                  ><div
                    ><dt>机构覆盖</dt><dd>{{ item.analystCount ?? '—' }}</dd></div
                  ></dl
                ></a
              ><p v-if="!halfYearDetails.length">所选时间内没有检索到半年报披露。</p></article
            ><article
              ><h4>核对口径</h4
              ><ol
                ><li>确认报告期与公告类型，排除说明会、审计报告和募集资金公告。</li
                ><li>实际净利润、同比与一致预期回到原公告及财务模块交叉验证。</li
                ><li>AI 只提炼差异原因，不替代原始财务披露。</li></ol
              ></article
            ></div
          >
        </section>
      </div>
    </main>
  </PageWrapper>
</template>
<script setup lang="ts">
  import { computed, ref, watch, onBeforeUnmount } from 'vue';
  import ResearchRecords from './components/ResearchRecords.vue';
  import { eventFacts, knownNumber } from './researchInput';
  import { PageWrapper } from '@/components/Page';
  import {
    getMacroExpectations,
    getStockSnapshot,
    type MacroExpectationEvent,
    type StockSnapshotResponse,
  } from '@/api/hedgeResearch';
  import {
    getAccountResearchWatchlist,
    type AccountResearchWatchlistItem,
  } from '@/api/platform/researchWatchlist';
  import {
    getNewsRadar,
    streamFinancialAi,
    type RadarIndustry,
    type RadarPartialFailure,
  } from '@/api/financialAi';

  interface WatchFeedItem {
    id: string;
    stockCode: string;
    stockName: string;
    group: string;
    title: string;
    date: string;
    source: string;
    url: string;
  }
  const records = ref<InstanceType<typeof ResearchRecords>>();
  const feedFailed = ref(false);
  const watchFailed = ref(false);
  const eventsFailed = ref(false);
  function unavailable(key: string) {
    if (key === 'investment-news') return feedFailed.value;
    if (key === 'events') return eventsFailed.value;
    return watchFailed.value;
  }
  const loaded = ref(false),
    progress = ref(''),
    search = ref('');
  const tab = ref('investment-news'),
    industries = ref<RadarIndustry[]>([]),
    industryKey = ref('macro'),
    events = ref<MacroExpectationEvent[]>([]),
    macroStatus = ref('—'),
    watchlist = ref<AccountResearchWatchlistItem[]>([]),
    filings = ref<WatchFeedItem[]>([]),
    stockNews = ref<WatchFeedItem[]>([]),
    loading = ref(false),
    error = ref(''),
    generatedAt = ref('—'),
    partialFailures = ref<RadarPartialFailure[]>([]),
    groupFilter = ref(''),
    stockFilter = ref(''),
    days = ref(7),
    earningsOnly = ref(true),
    aiLoading = ref(false),
    aiResult = ref(''),
    aiError = ref(''),
    halfYearOpen = ref(false),
    halfYearDays = ref(3);
  const stockSnapshots = ref<Record<string, StockSnapshotResponse>>({});
  const industryDigests = ref<Record<string, string>>({});
  const bulk = ref({ running: false, done: 0, total: 0 });
  let controller: AbortController | null = null;
  const activeIndustry = computed(
    () => industries.value.find((i) => i.key === industryKey.value) || industries.value[0],
  );
  const groups = computed(() => [...new Set(watchlist.value.map((i) => i.group).filter(Boolean))]);
  const filteredWatchlist = computed(() =>
    watchlist.value.filter((i) => !groupFilter.value || i.group === groupFilter.value),
  );
  function safeUrl(url?: string | null) {
    return url && /^https?:\/\//i.test(url) ? url : undefined;
  }
  const matches = (text: string) => text.toLowerCase().includes(search.value.toLowerCase());
  const visibleEvents = computed(() =>
    events.value.filter(
      (e) => knownNumber(e.probability) && matches(e.label + ' ' + (e.originalLabel || '')),
    ),
  );
  const targetCount = computed(() => industries.value.filter((i) => i.items.length).length);
  function newsTime(value: string) {
    const local = value.replace(' ', 'T');
    if (/^\d{4}-\d{2}-\d{2}$/.test(local)) return Date.parse(local + 'T00:00:00+08:00');
    if (/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(local)) return Date.parse(local + '+08:00');
    return Date.parse(value);
  }
  function since(n: number) {
    return Math.floor((Date.now() + 8 * 36e5) / 864e5) * 864e5 - 8 * 36e5 - (n - 1) * 864e5;
  }
  const visibleWatchItems = computed(() => {
    const base = tab.value === 'filings' ? filings.value : stockNews.value;
    const cutoff = since(days.value);
    return base
      .filter(
        (i) =>
          (!groupFilter.value || i.group === groupFilter.value) &&
          (!stockFilter.value || i.stockCode === stockFilter.value) &&
          matches([i.title, i.stockCode, i.stockName, i.source].join(' ')) &&
          (tab.value !== 'filings' ||
            !earningsOnly.value ||
            /业绩|年报|年度报告|季度报告|季报|半年报|财报|预告/.test(i.title)) &&
          (!days.value || newsTime(i.date) >= cutoff),
      )
      .sort((a, b) => (newsTime(b.date) || 0) - (newsTime(a.date) || 0));
  });
  const tabs = computed(() => [
    { key: 'events', name: '事件概率', count: events.value.length },
    { key: 'filings', name: 'A股公告', count: filings.value.length },
    { key: 'stock-news', name: '公开新闻', count: stockNews.value.length },
    {
      key: 'investment-news',
      name: '赛道资讯',
      count: industries.value.reduce((n, i) => n + i.items.length, 0),
    },
  ]);
  const currentContext = computed(() =>
    tab.value === 'events'
      ? visibleEvents.value.map(eventFacts)
      : tab.value === 'filings' || tab.value === 'stock-news'
      ? visibleWatchItems.value.map(({ stockName, stockCode, date, title, source }) => ({
          stockName,
          stockCode,
          date,
          title,
          source,
        }))
      : (activeIndustry.value?.items || []).map(({ title, source, publishedAt }) => ({
          title,
          source,
          publishedAt,
        })),
  );
  watch(groupFilter, () => {
    stockFilter.value = '';
  });
  watch(tab, () => {
    search.value = '';
  });
  watch([tab, industryKey, groupFilter, stockFilter, days, earningsOnly, search], () => {
    aiResult.value = aiError.value = '';
  });
  const halfYearRows = computed(() => {
    const cutoff = since(halfYearDays.value);
    return filings.value.filter(
      (item) => /半年度报告|半年报|中期报告/.test(item.title) && newsTime(item.date) >= cutoff,
    );
  });
  const halfYearDetails = computed(() =>
    halfYearRows.value.map((item) => {
      const snapshot = stockSnapshots.value[item.stockCode];
      const financials = snapshot?.modules.financials?.data as
        | { period?: string; netProfit?: string; netProfitYoy?: string }
        | undefined;
      const consensus = snapshot?.modules.consensus?.data as { analystCount?: number } | undefined;
      return { ...item, financials, analystCount: consensus?.analystCount };
    }),
  );
  function rows(value: unknown) {
    if (Array.isArray(value)) return value;
    if (value && typeof value === 'object') {
      const object = value as Record<string, unknown>;
      const found = Object.values(object).find(Array.isArray);
      return Array.isArray(found) ? found : [];
    }
    return [];
  }
  function mapFeed(
    value: unknown,
    stock: AccountResearchWatchlistItem,
    kind: string,
  ): WatchFeedItem[] {
    return rows(value)
      .slice(0, 30)
      .map((raw, index) => {
        const item = raw as Record<string, unknown>;
        return {
          id: `${kind}-${stock.code}-${index}-${item.title || item.notice_date || ''}`,
          stockCode: stock.code,
          stockName: stock.name,
          group: stock.group,
          title: String(
            item.title || item.notice_title || item.news_title || item.公告标题 || '未命名信息',
          ),
          date: String(
            item.date ||
              item.publishedAt ||
              item.notice_date ||
              item.publish_time ||
              item.公告日期 ||
              '',
          ),
          source: String(item.source || item.media_name || item.文章来源 || kind),
          url: String(item.url || item.notice_url || item.article_url || ''),
        };
      });
  }
  async function loadAll(force = false) {
    if (loading.value || aiLoading.value) return;
    loading.value = true;
    aiResult.value = aiError.value = error.value = '';
    industryDigests.value = {};
    groupFilter.value = stockFilter.value = '';
    try {
      const [radar, macro, account] = await Promise.allSettled([
        getNewsRadar(force),
        getMacroExpectations(),
        getAccountResearchWatchlist(),
      ]);
      const feed = radar.status === 'fulfilled' ? radar.value : null;
      const predictions = macro.status === 'fulfilled' ? macro.value : null;
      feedFailed.value = !feed;
      watchFailed.value = account.status === 'rejected';
      eventsFailed.value = !predictions || predictions.status === 'error';
      if (feed) {
        industries.value = feed.industries || [];
        generatedAt.value = formatDate(feed.generatedAt);
      }
      partialFailures.value = [...(feed?.partialFailures || [])];
      if (!feed) failed('赛道资讯');
      events.value = predictions?.events || [];
      macroStatus.value = predictions
        ? {
            ready: '已更新',
            stale: '快照过期',
            no_data: '无数据',
            not_configured: '未配置',
            error: '读取失败',
          }[predictions.status] +
          ' · ' +
          formatDate(predictions.updatedAt)
        : '读取失败';
      if (!predictions || predictions.status === 'error') failed('Polymarket');
      if (account.status === 'rejected') failed('账号自选股');
      watchlist.value = account.status === 'fulfilled' ? account.value.items : [];
      if (watchlist.value.length > 20) error.value = '当前仅加载自选列表前 20 只证券。';
      filings.value = [];
      stockNews.value = [];
      stockSnapshots.value = {};
      await hydrateWatchlist(watchlist.value.slice(0, 20));
      loaded.value = true;
    } finally {
      loading.value = false;
    }
  }
  function failed(source: string) {
    partialFailures.value.push({ group: tab.value, source, message: '读取失败' });
  }
  async function hydrateWatchlist(items: AccountResearchWatchlistItem[]) {
    const snapshots = await Promise.allSettled(items.map((i) => getStockSnapshot(i.code, 'news')));
    snapshots.forEach((result, index) => {
      const stock = items[index];
      if (result.status !== 'fulfilled') {
        failed(stock.name || stock.code);
        return;
      }
      stockSnapshots.value[stock.code] = result.value;
      const { announcements, news } = result.value.modules;
      if (!announcements || announcements.meta.status === 'error') failed(stock.code + ' 公告');
      if (!news || news.meta.status === 'error') failed(stock.code + ' 新闻');
      filings.value.push(...mapFeed(announcements?.data, stock, '公告'));
      stockNews.value.push(...mapFeed(news?.data, stock, '新闻'));
    });
  }
  const contextTitle = computed(() =>
    tab.value === 'investment-news'
      ? activeIndustry.value?.name
      : tabs.value.find((i) => i.key === tab.value)?.name,
  );
  async function summarize() {
    if (aiLoading.value || loading.value || !currentContext.value.length) return;
    controller = new AbortController();
    aiLoading.value = true;
    aiResult.value = aiError.value = '';
    progress.value = '正在提炼' + contextTitle.value + '…';
    try {
      await streamFinancialAi(
        `请对“${contextTitle.value}”去重归纳，逐项列出日期、来源、影响路径、反方证据、信息缺口和后续验证点。区分事实与推断。标题不等于正文，不补造细节，事件概率仅代表市场定价，不给交易建议。`,
        currentContext.value.slice(0, 80),
        (text) => (aiResult.value += text),
        controller.signal,
      );
    } catch (reason) {
      aiResult.value = '';
      aiError.value = controller.signal.aborted
        ? '已停止提炼。'
        : reason instanceof Error
        ? reason.message
        : '提炼失败。';
    } finally {
      aiLoading.value = false;
      controller = null;
    }
  }
  async function summarizeIndustry(industry?: RadarIndustry) {
    if (aiLoading.value || loading.value || !industry?.items.length) return false;
    controller = new AbortController();
    aiLoading.value = true;
    aiResult.value = aiError.value = '';
    progress.value = '正在提炼 ' + industry.name + '…';
    let result = '';
    try {
      await streamFinancialAi(
        `提炼“${industry.name}”近期要点，合并同一事件，列明日期、来源、影响路径、反方证据和下一验证点。只根据给定标题和来源判断，不补造正文或事实，不给交易建议。`,
        industry.items
          .slice(0, 30)
          .map(({ title, source, publishedAt }) => ({ title, source, publishedAt })),
        (text) => {
          result += text;
        },
        controller.signal,
      );
      industryDigests.value[industry.key] = result;
      return true;
    } catch (reason) {
      aiError.value = controller.signal.aborted
        ? '已停止提炼。'
        : industry.name + ' · ' + (reason instanceof Error ? reason.message : '提炼失败。');
      return false;
    } finally {
      aiLoading.value = false;
      controller = null;
    }
  }
  async function summarizeAllIndustries() {
    if (bulk.value.running || aiLoading.value || loading.value) return;
    const targets = industries.value.filter((i) => i.items.length);
    bulk.value = { running: true, done: 0, total: targets.length };
    for (const industry of targets) {
      if (!bulk.value.running || !(await summarizeIndustry(industry))) break;
      bulk.value.done++;
    }
    bulk.value.running = false;
  }
  function cancelAi() {
    bulk.value.running = false;
    controller?.abort();
  }
  onBeforeUnmount(cancelAi);
  function sourceText(industry?: RadarIndustry) {
    if (industry)
      return industry.items
        .map((i) =>
          [formatDate(i.publishedAt), i.source, i.title, safeUrl(i.url)]
            .filter(Boolean)
            .join(' · '),
        )
        .join('\n');
    if (tab.value === 'events')
      return visibleEvents.value
        .slice(0, 80)
        .map((i) =>
          [i.label, formatDate(i.history.at(-1)?.observedAt), safeUrl(i.sourceUrl)].join(' · '),
        )
        .join('\n');
    return visibleWatchItems.value
      .slice(0, 80)
      .map((i) => [i.date, i.stockName, i.title, i.source, safeUrl(i.url)].join(' · '))
      .join('\n');
  }
  function saveNote() {
    if (aiLoading.value || !aiResult.value) return;
    records.value?.save({
      title: contextTitle.value + ' · 资讯提炼',
      text: aiResult.value,
      sources: sourceText(tab.value === 'investment-news' ? activeIndustry.value : undefined),
    });
  }
  function saveIndustryNote(industry?: RadarIndustry) {
    if (!industry || aiLoading.value) return;
    records.value?.save({
      title: industry.name + ' · 赛道要点',
      text: industryDigests.value[industry.key],
      sources: sourceText(industry),
    });
  }
  function formatDate(v: unknown) {
    if (!v) return '—';
    const value = String(v);
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
    const t = newsTime(value);
    return Number.isFinite(t)
      ? new Date(t).toLocaleString('zh-CN', {
          timeZone: 'Asia/Shanghai',
          year: 'numeric',
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          hour12: false,
        })
      : '—';
  }
  function categoryName(v: string) {
    return (
      (
        {
          monetary_policy: '货币政策',
          macro: '宏观',
          geopolitics: '地缘政治',
          election: '选举',
        } as Record<string, string>
      )[v] || v
    );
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
  .filters {
    padding: 18px;
    border: 1px solid #dbe4ed;
    border-radius: 10px;
    background: #fff;
    box-shadow: 0 2px 8px rgb(15 23 42/5%);
  }

  .hero,
  .card header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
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
    line-height: 1.6;
  }

  .page > * {
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .filters input[type='search'] {
    width: min(320px, 100%);
    min-width: 0;
    padding: 7px 10px;
    border: 1px solid var(--hair);
    border-radius: 6px;
    background: var(--paper);
    color: var(--ink);
  }

  button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .primary,
  .quiet,
  .danger,
  .main-tabs button,
  .industry-tabs button {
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

  .main-tabs,
  .industry-tabs {
    display: flex;
    gap: 7px;
    overflow: auto;
  }

  .main-tabs {
    padding: 5px;
    border: 1px solid #dbe4ed;
    border-radius: 9px;
    background: #f3f6f9;
  }

  .main-tabs button,
  .industry-tabs button {
    border: 0;
    background: transparent;
    color: #667085;
    white-space: nowrap;
  }

  .main-tabs button.active {
    background: #fff;
    box-shadow: 0 1px 4px rgb(15 23 42/10%);
    color: #1f5cc4;
  }

  .main-tabs small,
  .industry-tabs small {
    margin-left: 7px;
  }

  .industry-tabs {
    flex-wrap: wrap;
  }

  .industry-tabs button {
    border: 1px solid #dbe4ed;
    background: #fff;
  }

  .industry-tabs button.active {
    border-color: #2f6fed;
    background: #eef5ff;
    color: #1f5cc4;
  }

  .industry-tabs i {
    display: inline-block;
    width: 7px;
    height: 7px;
    margin-right: 6px;
    border-radius: 50%;
  }

  .filters {
    display: flex;
    gap: 14px;
    align-items: end;
  }

  .filters label {
    display: grid;
    gap: 5px;
    color: #667085;
    font-size: 12px;
    font-weight: 700;
  }

  .filters select {
    min-width: 160px;
    height: 36px;
    padding: 0 9px;
    border: 1px solid #d5dee8;
    border-radius: 6px;
    background: #fff;
  }

  .filters .check {
    display: flex;
    align-items: center;
    padding-bottom: 8px;
  }

  .event-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    margin-top: 14px;
  }

  .event-grid article {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 7px;
    padding: 14px;
    border: 1px solid #e2e8ef;
    border-radius: 8px;
    background: #fbfcfe;
  }

  .event-grid article > b {
    grid-column: 1/-1;
  }

  .event-grid span,
  .event-grid small {
    color: #758196;
  }

  .event-grid strong {
    color: #1f5cc4;
    font-size: 22px;
  }

  .feed-row {
    display: grid;
    grid-template-columns: 105px 180px 1fr 90px;
    gap: 12px;
    padding: 12px 0;
    border-bottom: 1px solid #edf0f3;
    color: #344054;
    text-decoration: none;
  }

  .feed-row time,
  .feed-row span,
  .feed-row em {
    color: #758196;
    font-size: 12px;
    font-style: normal;
  }

  .feed-row:hover strong {
    color: #1f5cc4;
  }

  .industry-actions {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .industry-actions > span {
    color: #758196;
    font-size: 12px;
  }

  .industry-digest {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 10px;
    margin: 14px 0;
    padding: 14px;
    border: 1px solid #bfd2ff;
    border-radius: 8px;
    background: #f6f9ff;
  }

  .industry-digest pre {
    grid-column: 1/-1;
    margin: 0;
    color: #344054;
    font: inherit;
    line-height: 1.7;
    white-space: pre-wrap;
  }

  .ai-summary {
    border-left: 4px solid #2f6fed;
  }

  .ai-summary pre {
    max-height: 500px;
    overflow: auto;
    font: inherit;
    line-height: 1.72;
    white-space: pre-wrap;
  }

  .error {
    color: #b42318;
  }

  .empty {
    padding: 18px 0;
  }

  .modal-mask {
    display: grid;
    position: fixed;
    z-index: 1000;
    padding: 24px;
    background: rgb(15 23 42 / 42%);
    inset: 0;
    place-items: center;
  }

  .half-year {
    width: min(920px, 100%);
    max-height: 82vh;
    padding: 20px;
    overflow: auto;
    border-radius: 10px;
    background: #fff;
    box-shadow: 0 24px 70px rgb(15 23 42 / 24%);
  }

  .half-year > header,
  .half-year-groups {
    display: flex;
    justify-content: space-between;
    gap: 18px;
  }

  .half-year-tabs {
    display: flex;
    gap: 6px;
    margin: 16px 0;
  }

  .half-year-tabs button {
    padding: 7px 10px;
    border: 1px solid #dbe4ed;
    border-radius: 6px;
    background: #fff;
    color: #667085;
  }

  .half-year-tabs button.active {
    border-color: #2f6fed;
    background: #eef5ff;
    color: #1f5cc4;
  }

  .half-year-groups article {
    flex: 1;
    padding: 14px;
    border: 1px solid #e2e8ef;
    border-radius: 8px;
  }

  .half-year-groups a {
    display: grid;
    gap: 5px;
    padding: 10px 0;
    border-bottom: 1px solid #edf0f3;
    color: #344054;
    text-decoration: none;
  }

  .half-year-groups small {
    color: #758196;
  }

  .half-year-groups dl {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
    margin: 5px 0 0;
  }

  .half-year-groups dl div {
    padding: 7px;
    border-radius: 5px;
    background: #f5f7fa;
  }

  .half-year-groups dt {
    color: #758196;
    font-size: 11px;
  }

  .half-year-groups dd {
    margin: 2px 0 0;
    color: #17212f;
    font-weight: 700;
  }

  button:focus-visible,
  a:focus-visible,
  select:focus-visible {
    outline: 3px solid rgb(47 111 237/22%);
    outline-offset: 2px;
  }

  @media (max-width: 850px) {
    .hero,
    .card header {
      flex-direction: column;
      align-items: flex-start;
    }

    .industry-actions {
      flex-direction: column;
      align-items: flex-start;
    }

    .filters {
      flex-direction: column;
      align-items: stretch;
    }

    .main-tabs {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .event-grid {
      grid-template-columns: 1fr;
    }

    .half-year-groups {
      flex-direction: column;
    }

    .feed-row {
      grid-template-columns: 1fr;
    }

    .industry-tabs {
      flex-wrap: nowrap;
    }
  }
</style>
