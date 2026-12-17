<template>
  <div class="estate">
    <div v-for="block in blocks" :key="block.title" class="block">
      <div class="rt-tools"
        ><strong>{{ block.title }}</strong>
        <small>{{ block.date }} · {{ block.source }}{{ block.stale ? ' · 更新延迟' : '' }}</small>
        <a
          v-for="link in block.links.filter((pair) => pair[1])"
          :key="link[0]"
          :href="String(link[1])"
          target="_blank"
          rel="noopener"
          >{{ link[0] }} ↗</a
        >
      </div>
      <div v-if="block.busy || block.error" class="rt-feedback" role="status"
        >{{ block.busy ? '正在读取…' : block.error }}
        <button v-if="block.error" class="rt-btn" @click="block.retry">重试</button></div
      >
      <template v-else>
        <div class="rt-grid">
          <div v-for="card in block.cards" :key="card[0]" class="rt-stat">
            {{ card[0] }}<b>{{ card[1] }}</b
            ><small>{{ card[2] }}</small>
          </div>
        </div>
        <div class="estate-charts">
          <FinancingChart
            v-for="chart in block.charts"
            :key="chart.title"
            :title="chart.title"
            :rows="chart.rows"
            :lines="chart.lines"
            :note="chart.note"
            :initial-range="0"
            :independent-dates="chart.step"
            allow-table
          />
        </div>
      </template>
    </div>
  </div>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import FinancingChart, {
    type FinanceRow,
    type FinanceLine,
  } from '../aShare/components/FinancingChart.vue';
  import { useResearchTopic } from '../composables/useResearchTopic';

  type Row = { date: string; [k: string]: string | number | null };
  const homes = useResearchTopic<{ rows: Row[] }>(() => ['homes']);
  const property = useResearchTopic<{ rows: Row[] }>(() => ['property']);
  const credit = useResearchTopic<{ cities: Row[]; rates: Row[]; loans: Row[] }>(() => [
    'housing-credit',
  ]);
  const colors = ['#2563eb', '#e59022', '#0e9f78', '#825bd0'];
  function makeChart(
    title: string,
    source: Row[],
    fields: string[][],
    unit: string,
    note: string,
    mode = '',
  ) {
    const lines: FinanceLine[] = fields.map(([key, name], i) => ({
      key,
      name,
      color: colors[i],
      unit,
      bar: mode === 'bar',
      step: key === 'fund',
    }));
    const rows: FinanceRow[] = source.map((r) => {
      const row: FinanceRow = {
        date: r.date,
        qualityNote: r.qualityNote || note + ' · ' + r.date.slice(0, 7),
      };
      for (const [key] of fields)
        if (mode !== 'step' || key in r) row[key] = r[key] == null ? null : Number(r[key]);
      return row;
    });
    return { title, lines, rows, note, step: mode === 'step' };
  }
  const number = (n: unknown, unit = '') =>
    n == null ? '—' : Number(n).toLocaleString('zh-CN', { maximumFractionDigits: 2 }) + unit;
  const percent = (n: unknown) =>
    n == null ? '—' : (Number(n) > 0 ? '+' : '') + Number(n).toFixed(2) + '%';
  const labels = ['70 城', '一线', '二线', '三线'];
  const fields = [
    ['investment', '房地产开发投资'],
    ['area', '新建商品房销售面积'],
    ['sales', '新建商品房销售额'],
    ['start', '房屋新开工面积'],
    ['construction', '房屋施工面积'],
    ['completion', '房屋竣工面积'],
    ['funds', '房企到位资金'],
    ['mortgage', '其中个人按揭贷款'],
    ['inventory', '商品房待售面积'],
    ['resaleArea', '二手房网签面积'],
  ];
  const blocks = computed(() => {
    const cities = credit.data.value?.cities || [],
      rates = credit.data.value?.rates || [],
      loans = credit.data.value?.loans || [];
    const development = property.data.value?.rows || [],
      prices = homes.data.value?.rows || [];
    const city = cities.at(-1),
      prop = development.at(-1),
      home = prices.at(-1),
      loan = loans.at(-1),
      rate = rates.at(-1),
      quote = rates.filter((r) => r.one != null).at(-1);
    const yearLoans = loans.filter((r) => r.date.slice(0, 4) === loan?.date.slice(0, 4));
    const total =
      loan && yearLoans.length === Number(loan.date.slice(5, 7))
        ? yearLoans.reduce((a, r) => a + Number(r.loans), 0)
        : null;
    const status = (s: typeof credit | typeof property) => ({
      busy: s.busy.value,
      error: s.error.value,
      stale: s.snapshot.value?.stale,
      retry: s.load,
    });
    return [
      {
        ...status(credit),
        title: '重点城市二手房',
        source: '已核实月报',
        date: city?.date.slice(0, 7),
        links: [
          ['北京', city?.beijing],
          ['上海', city?.shanghai],
          ['20 城', city?.market],
          ['中指研究院', city?.prices],
        ],
        cards: [
          ['北京二手住宅网签', number(city?.bj, ' 套'), city?.date.slice(0, 7)],
          [
            '上海二手房成交',
            number(city?.sh, ' 套'),
            '同比 ' +
              percent(city?.shYoy) +
              ' · 年累计 ' +
              number(city?.shYtd, ' 套') +
              '（' +
              percent(city?.shYtdYoy) +
              '）',
          ],
          [
            '重点 20 城成交面积',
            number(city?.area, ' 万㎡'),
            '环比 ' +
              percent(city?.areaMom) +
              ' · 年累计 ' +
              number(city?.areaYtd, ' 万㎡') +
              '（' +
              percent(city?.areaYtdYoy) +
              '）',
          ],
        ],
        charts: [
          makeChart(
            '北京 / 上海二手房月度成交',
            cities,
            [
              ['bj', '北京'],
              ['sh', '上海'],
            ],
            '套',
            '北京市住建委 / 中房网',
          ),
          makeChart(
            '百城二手住宅价格环比',
            cities,
            [
              ['all', '百城'],
              ['first', '一线'],
              ['second', '二线'],
              ['third', '三四线'],
            ],
            '%',
            '中指研究院',
          ),
        ],
      },
      {
        ...status(property),
        title: '全国房地产开发与销售',
        source: '国家统计局',
        date: prop?.date.slice(0, 7),
        links: [['原始发布', prop?.url]],
        cards: fields.map(([key, name]) => [
          name,
          number(
            prop?.[key],
            ['investment', 'sales', 'funds', 'mortgage'].includes(key) ? ' 亿元' : ' 万㎡',
          ),
          (key === 'inventory' ? '月末' : '年内累计') + ' · 同比 ' + percent(prop?.[key + 'Yoy']),
        ]),
        charts: [
          makeChart(
            '开发投资与新开工 · 累计同比',
            development,
            [
              ['investmentYoy', '开发投资'],
              ['startYoy', '新开工面积'],
            ],
            '%',
            '国家统计局',
          ),
          makeChart(
            '商品房销售 · 累计同比',
            development,
            [
              ['areaYoy', '销售面积'],
              ['salesYoy', '销售额'],
              ['resaleAreaYoy', '二手房网签面积'],
            ],
            '%',
            '国家统计局 / 住建部',
          ),
        ],
      },
      {
        ...status(homes),
        title: '70 个大中城市住宅价格',
        source: '国家统计局 · 城市指数等权平均',
        date: home?.date.slice(0, 7),
        links: [['原始发布', home?.url]],
        cards: ['new', 'resale'].flatMap((k) =>
          labels.map((name, i) => [
            (k === 'new' ? '新房' : '二手房') + ' · ' + name,
            '环比 ' + percent(home?.[k + i + 'Mom']),
            '同比 ' + percent(home?.[k + i + 'Yoy']),
          ]),
        ),
        charts: ['new', 'resale'].map((k) =>
          makeChart(
            (k === 'new' ? '新建商品住宅' : '二手住宅') + '价格 · 同比',
            prices,
            labels.map((name, i) => [k + i + 'Yoy', name]),
            '%',
            '国家统计局 · 一线 4 城 / 二线 31 城 / 三线 35 城',
          ),
        ),
      },
      {
        ...status(credit),
        title: '房贷利率与信贷',
        source: '中国人民银行 / 全国银行间同业拆借中心',
        date: quote?.date,
        links: [
          ['公积金利率公告', 'https://app.www.gov.cn/govdata/gov/202505/07/528461/article.html'],
        ],
        cards: [
          ['LPR 5 年期以上', number(quote?.five, '%'), quote?.date],
          ['LPR 1 年期', number(quote?.one, '%'), quote?.date],
          [
            '首套公积金贷款 · 5 年以上',
            number(rate?.fund, '%'),
            String(rate?.effective) + ' 起执行',
          ],
          [
            '新增人民币贷款',
            number(loan?.loans, ' 亿元'),
            loan?.date.slice(0, 7) + ' · 年累计 ' + number(total, ' 亿元'),
          ],
        ],
        charts: [
          makeChart(
            'LPR 与公积金贷款利率',
            rates,
            [
              ['five', 'LPR 5 年以上'],
              ['one', 'LPR 1 年'],
              ['fund', '公积金首套 5 年以上'],
            ],
            '%',
            '全国银行间同业拆借中心 / 中国人民银行',
            'step',
          ),
          makeChart(
            '新增人民币贷款 · 近 36 个月',
            loans,
            [['loans', '当月新增']],
            '亿元',
            '中国人民银行',
            'bar',
          ),
        ],
      },
    ];
  });
</script>
<style scoped>
  .estate,
  .block {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    gap: 12px;
  }

  .block {
    padding-top: 20px;
  }

  .block + .block {
    border-top: 1px solid var(--strategy-border);
  }

  .block .rt-tools {
    margin-bottom: 0;
  }

  .rt-tools a {
    color: var(--strategy-accent);
    font-size: 12px;
  }

  .block .rt-grid {
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr));
  }

  .block .rt-stat b {
    font-size: 18px;
  }

  .estate-charts {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 465px), 1fr));
  }
</style>
