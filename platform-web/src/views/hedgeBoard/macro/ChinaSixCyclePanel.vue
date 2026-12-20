<template>
  <article class="six-cycle">
    <header class="six-cycle__header">
      <h2>中国经济六周期</h2>
      <p>货币、信用、增长与多资产配置 · 因子快照 {{ sixCycleModel.asOf }}</p>
      <a :href="reportUrl" target="_blank" rel="noopener noreferrer">
        国盛证券研究所 · 2024-12-28 研报原文
      </a>
    </header>

    <nav class="six-cycle__chapters" aria-label="六周期研究章节">
      <button type="button" :aria-pressed="!chapter" @click="chapter = null">模型工作台</button>
      <button
        v-for="item in sixCycleChapters"
        :key="item.id"
        type="button"
        :aria-pressed="chapter?.id === item.id"
        @click="chapter = item"
      >
        {{ item.label }}
      </button>
    </nav>

    <section v-if="!chapter" class="six-cycle__topic" aria-labelledby="cycle-workbench">
      <h3 id="cycle-workbench">因子、回测与推演</h3>
      <nav class="six-cycle__chapters" aria-label="模型工作台视图">
        <button
          v-for="item in workbenchTabs"
          :key="item.id"
          type="button"
          :aria-pressed="workbench === item.id"
          @click="workbench = item.id"
          >{{ item.label }}</button
        >
      </nav>
      <template v-if="workbench === 'factor'">
        <div class="six-cycle__scenario">
          <div class="six-cycle__inputs">
            <div>
              <label for="six-cycle-observation">历史观察日</label>
              <select id="six-cycle-observation" v-model="observation">
                <option v-for="date in observationDates" :key="date" :value="date">{{
                  date
                }}</option>
              </select>
            </div>
            <button :disabled="!selectedMonth" @click="shiftObservation(-1)">上期</button>
            <button :disabled="observation === observationDates[0]" @click="shiftObservation(1)"
              >下期</button
            >
            <button
              :disabled="observation === observationDates[0]"
              @click="observation = observationDates[0]"
              >最新一期</button
            >
          </div>
          <div class="six-cycle__timeline" role="group" aria-label="近十二期阶段">
            <button
              v-for="month in recent"
              :key="month.date"
              :aria-pressed="observation === month.date"
              @click="observation = month.date"
            >
              <small>{{ month.date.slice(2, 7) }}</small
              >{{ month.stage?.name || '缺数' }}
            </button>
          </div>
          <div class="six-cycle__result" aria-live="polite">
            <h4
              >{{ observedStage?.name ?? '阶段数据不足' }} <small>{{ observation }}</small></h4
            >
            <p v-if="carriedStage">当前因子组合未匹配六个基础阶段，沿用上一有效阶段。</p>
            <p v-if="observedStage"
              >连续 {{ duration }} 期 · {{ observedStage.style }}风格 · 模型历史配置
              {{ observedStage.assets }}</p
            >
            <dl>
              <div v-for="[name, value] in observedFactors" :key="name"
                ><dt>{{ name }}</dt
                ><dd>{{ value }}</dd></div
              >
            </dl>
            <p
              >贷款余额
              {{ sixCycleModel.creditRange.join(' 至 ') || '暂无' }}。历史公布日缺失时，以次月 20
              日作为信号可得日。</p
            >
          </div>
        </div>
        <p
          >政策工具资料不足时，货币阶段使用可得工具代理分数。标准扩散指数需要七类政策工具和市场利率全部可用。</p
        >
        <div class="six-cycle__figures">
          <ChinaSixCycleFigure
            v-for="panel in sixCycleModel.factorPanels"
            :key="panel.title"
            :title="panel.title || '因子历史'"
            :panels="[{ ...panel, title: undefined }]"
          />
          <ChinaSixCycleFigure
            class="six-cycle__figure--wide"
            title="政策工具覆盖"
            :panels="[sixCycleModel.policies]"
          />
        </div>
      </template>
      <template v-else-if="workbench === 'backtest'">
        <div class="six-cycle__inputs">
          <div>
            <label for="six-cycle-backtest-source">周期样本</label>
            <select id="six-cycle-backtest-source" v-model="backtestSource">
              <option value="local">平台因子复算</option>
              <option value="archive">研报阶段回放</option>
            </select>
          </div>
          <div>
            <label for="six-cycle-strategy">策略</label>
            <select id="six-cycle-strategy" v-model="strategy">
              <option value="asset">大类资产与风险预算</option>
              <option value="style">成长与价值</option>
              <option value="sector">六类行业组合</option>
            </select>
          </div>
        </div>
        <p>{{ backtestNote }}</p>
        <template v-if="selectedStrategy">
          <p
            >回测区间 {{ selectedStrategy.nav.labels[0] }} 至
            {{ selectedStrategy.nav.labels.at(-1) }}</p
          >
          <ChinaSixCycleFigure
            title="配置策略净值与业绩"
            :panels="[selectedStrategy.nav, selectedStrategy.performance]"
          />
          <div class="six-cycle__figures">
            <ChinaSixCycleFigure title="各阶段年化收益" :panels="[selectedStrategy.stageReturns]" />
            <ChinaSixCycleFigure
              v-if="selectedStrategy.weights"
              title="风险预算及现金仓位"
              :panels="[selectedStrategy.weights]"
            />
          </div>
        </template>
        <p v-else>当前样本缺少匹配的阶段或资产行情。</p>
      </template>
      <template v-else>
        <div class="six-cycle__inputs">
          <div>
            <label for="six-cycle-var-lag">VAR 滞后阶数</label>
            <select id="six-cycle-var-lag" v-model="varLag">
              <option value="1">1 个月</option>
              <option value="3">3 个月</option>
              <option value="6">6 个月</option>
            </select>
          </div>
        </div>
        <p
          >以研报截至 2024 年 11 月的曲线读数估计 VAR，递推未来 24
          个月。复算使用公开图中的近似输入，训练区间和参数可与原报告不同。</p
        >
        <div class="six-cycle__figures">
          <ChinaSixCycleFigure
            v-for="panel in sixCycleModel.var[varLag]"
            :key="panel.title ?? 'future'"
            :title="panel.title ?? '未来阶段路径'"
            :panels="[{ ...panel, title: undefined }]"
          />
        </div>
        <ChinaSixCycleFigure
          v-if="sixCycleModel.probabilities"
          title="资产收益隐含概率复算"
          :panels="[sixCycleModel.probabilities]"
        />
        <p v-else>资产隐含概率复算需要训练窗口覆盖六个阶段。可在「周期推演」查看研报的历史概率。</p>
        <p v-if="sixCycleModel.probabilityCoverage">
          训练样本 {{ sixCycleModel.probabilityCoverage.first }} 至
          {{ sixCycleModel.probabilityCoverage.last }}，共
          {{ sixCycleModel.probabilityCoverage.samples }} 个月。 用中证全指、创业板指、中证红利、10
          年国债久期代理、布伦特原油与铜、人民币金价的季度变动复算。
        </p>
      </template>
    </section>

    <section v-if="chapter?.id === 'fiscal'" class="six-cycle__topic">
      <h3>阶段 7 情景回放</h3>
      <div class="six-cycle__inputs">
        <div>
          <label for="six-cycle-fiscal">广义赤字率阈值</label>
          <select id="six-cycle-fiscal" v-model="fiscalThreshold">
            <option value="0">高于均值</option>
            <option value="1">高于 1 倍标准差</option>
            <option value="2">高于 2 倍标准差</option>
          </select>
        </div>
      </div>
      <p>在阶段 6 中叠加财政扩张条件。回放使用研报月度阶段和广义赤字率近似读数。</p>
      <ChinaSixCycleFigure
        title="广义赤字率与阶段 7"
        :panels="[sixCycleModel.fiscal[fiscalThreshold]]"
      />
    </section>

    <section v-if="chapter?.id === 'design'" class="six-cycle__scenario" aria-labelledby="scenario">
      <h3 id="scenario">六阶段情景</h3>
      <div class="six-cycle__inputs">
        <div>
          <label for="six-cycle-money">货币</label>
          <select id="six-cycle-money" v-model.number="money">
            <option :value="1">宽松 ↑</option>
            <option :value="-1">收紧 ↓</option>
          </select>
        </div>
        <div>
          <label for="six-cycle-credit">信用</label>
          <select id="six-cycle-credit" v-model.number="credit">
            <option :value="1">扩张 ↑</option>
            <option :value="-1">收缩 ↓</option>
          </select>
        </div>
        <div>
          <label for="six-cycle-growth">增长</label>
          <select id="six-cycle-growth" v-model.number="growth">
            <option :value="1">上行 ↑</option>
            <option :value="-1">下行 ↓</option>
          </select>
        </div>
        <div v-if="!matchedStage">
          <label for="six-cycle-previous">上一期阶段</label>
          <select id="six-cycle-previous" v-model.number="previous">
            <option :value="null">选择阶段</option>
            <option v-for="stage in sixCycleStages" :key="stage.id" :value="stage.id">
              {{ stage.id }} · {{ stage.name }}
            </option>
          </select>
        </div>
      </div>

      <div class="six-cycle__result" aria-live="polite">
        <template v-if="scenarioStage">
          <h4
            >{{ scenarioStage.name }} <small>阶段 {{ scenarioStage.id }}</small></h4
          >
          <p v-if="!matchedStage">三因子组合未直接匹配，延续上一期阶段。</p>
          <dl>
            <div
              ><dt>大类资产回测仓位</dt><dd>{{ scenarioStage.assets }}</dd></div
            >
            <div
              ><dt>风格</dt><dd>{{ scenarioStage.style }}</dd></div
            >
            <div
              ><dt>行业回测仓位</dt><dd>{{ scenarioStage.sectors }}</dd></div
            >
          </dl>
        </template>
        <p v-else>三因子组合未直接匹配。选择上一期阶段后可查看延续结果。</p>
      </div>

      <div class="six-cycle__stages" role="group" aria-label="选择六周期阶段">
        <button
          v-for="stage in sixCycleStages"
          :key="stage.id"
          type="button"
          :aria-pressed="matchedStage?.id === stage.id"
          @click="[money, credit, growth] = stage.directions"
        >
          {{ stage.name }}
        </button>
      </div>
    </section>

    <section v-for="topic in chapter?.topics" :key="topic.title" class="six-cycle__topic">
      <h3>{{ topic.title }}</h3>
      <p>{{ topic.note }}</p>
      <div class="six-cycle__figures">
        <ChinaSixCycleFigure
          v-for="figure in sixCycleFigures.slice(topic.figures[0] - 1, topic.figures[1])"
          :key="figure.number"
          :title="figure.title"
          :number="figure.number"
          :basis="figureBasis[figure.basis]"
          :panels="figure.panels"
          :class="{ 'six-cycle__figure--wide': figure.wide }"
        />
      </div>
    </section>
  </article>
</template>

<script setup lang="ts">
  import { computed, shallowRef, ref } from 'vue';
  import ChinaSixCycleFigure from './ChinaSixCycleFigure.vue';
  import {
    matchSixCycleStage,
    sixCycleChapters,
    sixCycleFigures,
    sixCycleModel,
    sixCycleStages,
  } from './chinaSixCycle';

  const reportUrl = 'https://mp.weixin.qq.com/s/2QnWSYhLdXztIuUEDAYOnA';
  const chapter = shallowRef<(typeof sixCycleChapters)[number] | null>(null);
  const figureBasis = {
    rule: '研报规则',
    value: '研报表值',
    read: '研报图读数 · 约值',
    trace: '研报曲线采样 · 约值',
  };
  const workbenchTabs = [
    { id: 'factor', label: '历史因子' },
    { id: 'backtest', label: '配置回测' },
    { id: 'forecast', label: '模型推演' },
  ] as const;
  const workbench = ref<(typeof workbenchTabs)[number]['id']>('factor');
  const observationDates = sixCycleModel.monthly.labels.slice().reverse();
  const observation = ref(observationDates[0]);
  const selectedMonth = computed(() => sixCycleModel.monthly.labels.indexOf(observation.value));
  const observedValue = (name: string, index = selectedMonth.value) =>
    sixCycleModel.monthly.series.find((line) => line.name === name)?.values[index];
  const recent = sixCycleModel.monthly.labels
    .map((date, i) => ({
      date,
      stage: sixCycleStages.find((s) => s.id === observedValue('阶段', i)),
    }))
    .slice(-12);
  function shiftObservation(n: number) {
    observation.value = sixCycleModel.monthly.labels[selectedMonth.value + n] ?? observation.value;
  }
  const duration = computed(() => {
    let start = selectedMonth.value;
    while (start > 0 && observedValue('阶段', start - 1) === observedValue('阶段')) start--;
    return selectedMonth.value - start + 1;
  });
  const observedStage = computed(() =>
    sixCycleStages.find((stage) => stage.id === observedValue('阶段')),
  );
  const carriedStage = computed(() =>
    Boolean(
      observedStage.value &&
        !matchSixCycleStage(
          observedValue('货币') ?? NaN,
          observedValue('信用') ?? NaN,
          observedValue('增长') ?? NaN,
        ),
    ),
  );
  const observedFactors = computed(() => [
    ['货币', marketSign(observedValue('货币'), '宽松', '收紧')],
    ['信用', marketSign(observedValue('信用'), '扩张', '收缩')],
    ['增长', marketSign(observedValue('增长'), '上行', '下行')],
    ['货币输入覆盖', `${observedValue('覆盖') ?? '—'}/8`],
  ]);
  function marketSign(value: number | null | undefined, up: string, down: string) {
    return value == null ? '暂无' : value > 0 ? up : value < 0 ? down : '持平';
  }
  const backtestSource = ref<'local' | 'archive'>('local');
  const strategy = ref<'asset' | 'style' | 'sector'>('asset');
  const selectedStrategy = computed(() => sixCycleModel[backtestSource.value][strategy.value]);
  const backtestNote = computed(() => {
    const scope = backtestSource.value === 'local' ? '平台可得因子' : '研报月度阶段近似读数';
    const instruments = {
      asset: '沪深300ETF、十年国债ETF和黄金ETF',
      style: '创业板指与红利低波ETF',
      sector: '申万行业价格等权归入六组',
    };
    return `阶段来自${scope}。用${
      instruments[strategy.value]
    }作代理并按已知信号执行，收益未扣交易成本。`;
  });
  const varLag = ref<'1' | '3' | '6'>('3');
  const fiscalThreshold = ref<'0' | '1' | '2'>('0');
  const money = ref(1);
  const credit = ref(-1);
  const growth = ref(-1);
  const previous = ref<number | null>(null);

  const matchedStage = computed(() => matchSixCycleStage(money.value, credit.value, growth.value));
  const scenarioStage = computed(
    () => matchedStage.value ?? sixCycleStages.find((stage) => stage.id === previous.value),
  );
</script>

<style scoped lang="less">
  .six-cycle {
    display: grid;
    min-width: 0;
    max-width: 1180px;
    color: var(--strategy-text-1, #17364d);
    gap: 20px;

    h2,
    h3,
    h4,
    p,
    dl,
    dd {
      margin: 0;
    }

    h2 {
      font-size: clamp(22px, 3vw, 29px);
    }

    h3 {
      font-size: 17px;
    }

    p,
    dt {
      color: var(--strategy-text-2, #475569);
    }

    button,
    select {
      min-height: 36px;
      padding: 5px 10px;
      border: 1px solid var(--strategy-border, #dbe4ee);
      border-radius: 6px;
      background: var(--strategy-surface, #fff);
      color: inherit;
      cursor: pointer;
    }

    button[aria-pressed='true'] {
      border-color: #b6d3ff;
      background: #eef5ff;
      color: #1454b8;
    }

    button:focus-visible,
    select:focus-visible {
      outline: 2px solid var(--strategy-accent, #165dff);
      outline-offset: 2px;
    }
  }

  .six-cycle__header,
  .six-cycle__scenario,
  .six-cycle__topic {
    display: grid;
    min-width: 0;
    gap: 10px;
  }

  .six-cycle__header {
    justify-items: start;
    gap: 4px;
    padding: 4px 0;

    a {
      margin-top: 4px;
      font-size: 12px;
    }
  }

  .six-cycle__chapters,
  .six-cycle__stages {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .six-cycle__scenario,
  .six-cycle__result {
    padding: clamp(12px, 2vw, 20px);
    border: 1px solid var(--strategy-border, #dbe4ee);
    border-radius: 10px;
    background: var(--strategy-surface, #fff);
  }

  .six-cycle__inputs,
  .six-cycle__result dl {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 20px;
  }

  .six-cycle__inputs > div {
    display: grid;
    gap: 4px;
    font-size: 12px;
  }

  .six-cycle__inputs {
    align-items: end;
  }

  .six-cycle__timeline {
    display: grid;
    grid-template-columns: repeat(12, minmax(0, 1fr));
    gap: 5px;

    button {
      min-width: 0;
      padding: 6px 2px;
      font-size: 12px;
    }

    small {
      display: block;
      color: var(--strategy-text-3);
      font-size: 11px;
    }
  }

  @media (max-width: 1150px) {
    .six-cycle__timeline {
      grid-template-columns: repeat(6, minmax(0, 1fr));
    }
  }

  @media (max-width: 640px) {
    .six-cycle__timeline {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }

  .six-cycle__result {
    display: grid;
    gap: 6px;
    background: var(--strategy-bg, #f5f8fc);

    h4 {
      font-size: 18px;
    }

    small {
      margin-left: 4px;
      color: var(--strategy-text-2, #475569);
      font-size: 12px;
      font-weight: 400;
    }

    dt {
      font-size: 12px;
    }

    dd {
      font-weight: 600;
    }
  }

  .six-cycle__figures {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .six-cycle__figure--wide {
    grid-column: 1 / -1;
  }

  @media (max-width: 900px) {
    .six-cycle__figures {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
