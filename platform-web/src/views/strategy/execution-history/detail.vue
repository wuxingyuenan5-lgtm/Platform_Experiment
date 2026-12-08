<template>
  <PageWrapper title="执行记录详情">
    <div class="execution-record-detail">
      <Card :bordered="false" class="vg-panel">
        <div class="header">
          <div class="header__left">
            <Button size="small" @click="goBack">
              <template #icon><ArrowLeftOutlined /></template>
              返回
            </Button>
            <div class="header__title">
              <h3>{{ headline }}</h3>
              <p v-if="record">
                {{ record.strategyKey === 'venue_sync' ? '交易所订单' : '批次' }}
                {{ record.batchId }} · 追踪号 {{ record.traceId ?? '未记录' }}
              </p>
            </div>
          </div>
          <Space v-if="record">
            <Tag :color="statusColor(record.status)">{{ statusLabel(record.status) }}</Tag>
            <Button :loading="query.isFetching.value" @click="reload">
              <template #icon><ReloadOutlined /></template>
              刷新
            </Button>
          </Space>
        </div>

        <Alert
          v-if="errorMessage"
          type="error"
          show-icon
          :message="errorMessage"
          description="详情由批次、两腿订单、成交与执行步骤实时聚合，可稍后重试。"
        />

        <Spin v-if="query.isLoading.value && !record" class="detail-spin" />

        <template v-else-if="record">
          <p v-if="record.failureReason" class="failure-reason"> 失败原因：{{ failureReason }} </p>

          <section class="grid">
            <div class="cell">
              <span>策略</span><strong>{{ strategyLabel(record.strategyKey) }}</strong>
            </div>
            <div class="cell">
              <span>动作</span
              ><strong
                >{{ actionLabel(record.action) }} {{ directionLabel(record.direction) }}</strong
              >
            </div>
            <div class="cell">
              <span>标的</span><strong>{{ record.primarySymbol ?? '--' }}</strong>
            </div>
            <div class="cell">
              <span>成交数量</span><strong>{{ record.primaryQuantity ?? '--' }}</strong>
            </div>
            <div class="cell">
              <span>成交均价</span><strong>{{ formatAmount(record.primaryAveragePrice) }}</strong>
            </div>
            <div class="cell">
              <span>名义金额</span><strong>{{ formatAmount(record.notional) }}</strong>
            </div>
            <div class="cell">
              <span>手续费合计</span
              ><strong
                >{{ formatAmount(record.totalFees) }} {{ record.feeCurrency ?? '' }}
                <Tooltip v-if="feeTooltip(record)" :title="feeTooltip(record)">
                  <span class="fee-multi">明细</span>
                </Tooltip>
              </strong>
            </div>
            <div class="cell">
              <span>两腿完成度</span
              ><strong>{{ record.filledLegCount }} / {{ record.legCount }}</strong>
            </div>
            <div class="cell">
              <span>开始时间</span><strong>{{ formatDateTime(record.startedAt) }}</strong>
            </div>
            <div class="cell">
              <span>结束时间</span><strong>{{ formatDateTime(record.finishedAt) }}</strong>
            </div>
            <div class="cell">
              <span>总耗时</span
              ><strong>{{
                record.durationMs != null ? formatDuration(record.durationMs) : '进行中'
              }}</strong>
            </div>
            <div class="cell">
              <span>操作人</span><strong>{{ instruction?.requestedBy ?? '--' }}</strong>
            </div>
          </section>

          <section v-if="relatedRecord" class="related">
            <span>关联记录</span>
            <Button type="link" size="small" @click="openRelated(relatedRecord.id)">
              {{ actionLabel(relatedRecord.action) }} · {{ statusLabel(relatedRecord.status) }} ·
              {{ formatDateTime(relatedRecord.startedAt) }}
            </Button>
          </section>

          <div class="panel-title"><h4>资金记账</h4></div>
          <div v-if="!accounting" class="empty-hint">
            该记录没有可记账的成交（可能未成交或成交证据尚未落库）。
          </div>
          <template v-else>
            <div class="grid">
              <div class="cell">
                <span>现金净流</span>
                <strong>
                  {{ formatAmount(accounting.cashFlow) }} {{ accounting.settlementCurrency }}
                </strong>
              </div>
              <div class="cell">
                <span>资金费</span>
                <strong>
                  {{
                    accounting.funding.amount != null
                      ? `${formatAmount(accounting.funding.amount)} ${
                          accounting.settlementCurrency
                        }`
                      : fundingSourceLabel(accounting.funding.source)
                  }}
                </strong>
              </div>
              <div class="cell">
                <span>记账完整性</span>
                <strong :class="{ 'is-gap': accounting.missing.length }">
                  {{
                    accounting.missing.length ? `缺 ${accounting.missing.join(' / ')}` : '字段齐全'
                  }}
                </strong>
              </div>
            </div>
            <Table
              class="book-table"
              size="small"
              :columns="bookColumns"
              :data-source="bookRows"
              :pagination="false"
              row-key="role"
              :scroll="{ x: 1180 }"
            >
              <template #bodyCell="{ column, record: leg }">
                <template v-if="column.key === 'role'">{{ legRoleLabel(leg.role) }}</template>
                <template v-else-if="column.key === 'side'">{{ sideLabel(leg.side) }}</template>
                <template v-else-if="column.key === 'grossQuantity'">
                  {{ leg.grossQuantity }}
                  <Tooltip
                    v-if="leg.baseFee && leg.baseFee !== '0'"
                    :title="`毛成交 ${leg.grossQuantity} − 基础币手续费 ${leg.baseFee} = 净到账 ${leg.netQuantity}`"
                  >
                    <span class="fee-multi">净 {{ leg.netQuantity }}</span>
                  </Tooltip>
                </template>
                <template v-else-if="column.key === 'quoteFee'">
                  {{ formatAmount(leg.quoteFee) }} {{ leg.settlementCurrency }}
                </template>
                <template v-else-if="column.key === 'baseFee'">
                  {{
                    leg.baseFee && leg.baseFee !== '0' ? `${leg.baseFee} ${leg.baseCurrency}` : '--'
                  }}
                </template>
                <template v-else-if="column.key === 'cashFlow'">
                  <span :class="cashClass(leg.cashFlow)">
                    {{ formatAmount(leg.cashFlow) }} {{ leg.settlementCurrency }}
                  </span>
                </template>
                <template v-else-if="column.key === 'allInUnitPrice'">
                  {{ formatAmount(leg.allInUnitPrice) }}
                </template>
                <template v-else-if="column.key === 'feeComplete'">
                  <Tag :color="leg.feeComplete ? 'green' : 'orange'">
                    {{ leg.feeComplete ? '回执齐' : '缺回执' }}
                  </Tag>
                </template>
                <template v-else>{{ leg[column.key as string] ?? '--' }}</template>
              </template>
            </Table>

            <template v-if="roundTrip">
              <div class="panel-title"><h4>开平仓价差收敛</h4></div>
              <div class="grid">
                <div class="cell">
                  <span>开仓基差</span><strong>{{ formatAmount(roundTrip.basis.open) }}</strong>
                </div>
                <div class="cell">
                  <span>平仓基差</span><strong>{{ formatAmount(roundTrip.basis.close) }}</strong>
                </div>
                <div class="cell">
                  <span>收敛值</span>
                  <strong>{{ formatAmount(roundTrip.basis.convergence) }}</strong>
                </div>
                <div class="cell">
                  <span>收敛金额 · 价格贡献为负号</span>
                  <strong>
                    {{ formatAmount(roundTrip.basis.convergenceNotional) }}
                    {{ roundTrip.settlementCurrency }}
                  </strong>
                </div>
                <div class="cell">
                  <span>现货腿盈亏</span>
                  <strong :class="cashClass(roundTrip.result.spotLeg)">
                    {{ formatAmount(roundTrip.result.spotLeg) }}
                  </strong>
                </div>
                <div class="cell">
                  <span>永续腿盈亏</span>
                  <strong :class="cashClass(roundTrip.result.perpetualLeg)">
                    {{ formatAmount(roundTrip.result.perpetualLeg) }}
                  </strong>
                </div>
                <div class="cell">
                  <span>结算币手续费</span>
                  <strong>{{ formatAmount(roundTrip.result.tradingFees) }}</strong>
                </div>
                <div class="cell">
                  <span>基础币手续费</span>
                  <strong>
                    {{
                      roundTrip.result.feesInBaseAsset
                        ? `${roundTrip.result.feesInBaseAsset.quantity} ${
                            roundTrip.result.feesInBaseAsset.currency ?? ''
                          } ≈ ${formatAmount(roundTrip.result.feesInBaseAsset.estimatedValue)}`
                        : '--'
                    }}
                  </strong>
                </div>
                <div class="cell">
                  <span>资金费</span>
                  <strong>
                    {{
                      roundTrip.result.funding != null
                        ? formatAmount(roundTrip.result.funding)
                        : fundingSourceLabel(roundTrip.fundingSource ?? undefined)
                    }}
                  </strong>
                </div>
                <div class="cell">
                  <span>尾差（dust）</span>
                  <strong>
                    {{
                      roundTrip.result.dustValue != null
                        ? `${roundTrip.result.dustQuantity} ≈ ${formatAmount(
                            roundTrip.result.dustValue,
                          )}`
                        : '--'
                    }}
                  </strong>
                </div>
                <div class="cell">
                  <span>已实现盈亏</span>
                  <strong :class="cashClass(roundTrip.result.realized)">
                    {{ formatAmount(roundTrip.result.realized) }}
                    {{ roundTrip.settlementCurrency }}
                  </strong>
                </div>
                <div class="cell">
                  <span>盈亏口径</span>
                  <strong>
                    <Tag :color="roundTrip.result.pnlBasis === 'complete' ? 'green' : 'orange'">
                      {{ pnlBasisLabel(roundTrip.result.pnlBasis) }}
                    </Tag>
                  </strong>
                </div>
              </div>
              <p class="book-note">
                基差 = 现货价 − 永续价；收敛 = 开仓基差 − 平仓基差；价格盈亏 = −收敛 × 数量。
                本方向（买现货 / 卖永续）只有开仓基差为负（永续高于现货）时收敛才等于盈利；
                开仓基差为正时收敛同样是正数，但价格上是亏损，颜色只按两腿盈亏与已实现盈亏标注。
                结算币手续费已计入现金流，基础币手续费体现在净到账数量中，不重复扣减。
              </p>
            </template>

            <div class="panel-title"><h4>记账行</h4></div>
            <Table
              size="small"
              :columns="ledgerColumns"
              :data-source="accounting.ledger"
              :pagination="false"
              row-key="sequence"
              :scroll="{ x: 1220 }"
            >
              <template #bodyCell="{ column, record: row }">
                <template v-if="column.key === 'phase'">{{ actionLabel(row.phase) }}</template>
                <template v-else-if="column.key === 'leg'">{{ legRoleLabel(row.leg) }}</template>
                <template v-else-if="column.key === 'side'">{{ sideLabel(row.side) }}</template>
                <template v-else-if="column.key === 'cashFlow'">
                  <span :class="cashClass(row.cashFlow)">
                    {{ formatAmount(row.cashFlow) }}
                  </span>
                </template>
                <template v-else-if="column.key === 'quantity'">
                  {{ row.quantity }}
                  <Tooltip
                    v-if="row.baseFee && row.baseFee !== '0'"
                    :title="`净数量 ${row.netQuantity}`"
                  >
                    <span class="fee-multi">扣费后 {{ row.netQuantity }}</span>
                  </Tooltip>
                </template>
                <template v-else-if="column.key === 'quoteFee'">
                  {{ formatAmount(row.quoteFee) }}
                </template>
                <template v-else>{{ row[column.key as string] ?? '--' }}</template>
              </template>
            </Table>
          </template>

          <div class="panel-title"><h4>执行合规校验</h4></div>
          <div v-if="!compliance?.applicable" class="empty-hint">
            该记录没有永续腿冻结计划，资费执行校验不适用。
          </div>
          <template v-else>
            <div
              class="compliance-summary"
              :class="`is-${compliance.summary?.verdict ?? 'unverified'}`"
            >
              <strong>{{ verdictLabel(compliance.summary?.verdict) }}</strong>
              <span>
                通过 {{ compliance.summary?.passed ?? 0 }} / {{ compliance.summary?.total ?? 0 }}
                <em v-if="compliance.summary?.failed">· 失败 {{ compliance.summary.failed }}</em>
                <em v-if="compliance.summary?.unverified">
                  · 待核实 {{ compliance.summary.unverified }}
                </em>
              </span>
            </div>
            <ul class="check-list">
              <li
                v-for="item in compliance.checks"
                :key="item.key"
                :class="`is-${item.status}`"
                :title="CHECK_STATUS_LABELS[item.status] ?? item.status"
              >
                <span class="check-mark">{{ checkMark(item.status) }}</span>
                <div class="check-body">
                  <strong>{{ item.label }}</strong>
                  <small>
                    期望 {{ item.expected ?? '—' }} · 实际 {{ item.actual ?? '—' }}
                    <template v-if="item.detail"> · {{ item.detail }}</template>
                  </small>
                </div>
              </li>
            </ul>
          </template>

          <div class="panel-title"><h4>冻结执行参数</h4></div>
          <div v-if="!planLegRows.length" class="empty-hint">该记录未保存冻结执行计划。</div>
          <Table
            v-else
            row-key="role"
            size="small"
            :columns="planLegColumns"
            :data-source="planLegRows"
            :pagination="false"
            :scroll="{ x: 1080 }"
          >
            <template #bodyCell="{ column, record: leg }">
              <template v-if="column.key === 'role'">{{ legRoleLabel(leg.role) }}</template>
              <template v-else-if="column.key === 'side'">{{ directionLabel(leg.side) }}</template>
              <template v-else-if="column.key === 'policy'">
                {{ executionPolicyLabel(leg.executionPolicy) }}
              </template>
              <template v-else-if="column.key === 'reduceOnly'">
                {{ leg.reduceOnly ? '是' : '否' }}
              </template>
            </template>
          </Table>

          <div class="panel-title"><h4>永续委托序列</h4></div>
          <div v-if="!attemptRows.length" class="empty-hint">
            该批次未记录永续委托尝试（非资费策略，或指令尚未提交第一笔委托）。
          </div>
          <Table
            v-else
            row-key="attemptId"
            size="small"
            :columns="attemptColumns"
            :data-source="attemptRows"
            :pagination="false"
            :scroll="{ x: 1180 }"
          >
            <template #bodyCell="{ column, record: attempt }">
              <template v-if="column.key === 'createdAt'">{{
                formatDateTime(attempt.createdAt)
              }}</template>
              <template v-else-if="column.key === 'status'">
                <Tag :color="statusColor(attempt.status)">{{ statusLabel(attempt.status) }}</Tag>
              </template>
              <template v-else-if="column.key === 'quote'">
                <span v-if="attempt.quoteBid">{{ attempt.quoteBid }} / {{ attempt.quoteAsk }}</span>
                <span v-else class="muted">未落库</span>
              </template>
              <template v-else-if="column.key === 'cancel'">
                {{ formatDateTime(attempt.cancelTerminalAt) }}
              </template>
            </template>
          </Table>

          <div class="panel-title"><h4>现货释放序列</h4></div>
          <div v-if="!releaseRows.length" class="empty-hint">该批次未记录现货释放子指令。</div>
          <Table
            v-else
            row-key="childId"
            size="small"
            :columns="releaseColumns"
            :data-source="releaseRows"
            :pagination="false"
            :scroll="{ x: 940 }"
          >
            <template #bodyCell="{ column, record: release }">
              <template v-if="column.key === 'createdAt'">{{
                formatDateTime(release.createdAt)
              }}</template>
              <template v-else-if="column.key === 'status'">
                <Tag :color="statusColor(release.status)">{{ statusLabel(release.status) }}</Tag>
              </template>
            </template>
          </Table>

          <div class="panel-title"><h4>账户状态快照</h4></div>
          <div v-if="!accountSnapshots.length" class="empty-hint">该批次未记录账户快照。</div>
          <div v-else class="snapshot-grid">
            <article v-for="snapshot in accountSnapshots" :key="snapshot.id" class="snapshot-card">
              <header>
                <strong>{{ phaseLabel(snapshot.phase) }}</strong>
                <small>{{ formatDateTime(snapshot.capturedAt) }}</small>
              </header>
              <div class="snapshot-row"
                ><span>账户</span><em>{{ snapshot.accountId }}</em></div
              >
              <div class="snapshot-row">
                <span>可用</span
                ><em>{{ formatAmount(snapshot.available) }} {{ snapshot.currency ?? '' }}</em>
              </div>
              <div class="snapshot-row">
                <span>权益</span><em>{{ formatAmount(snapshot.equity) }}</em>
              </div>
              <div class="snapshot-row"
                ><span>持仓数</span><em>{{ snapshot.positionCount ?? '未记录' }}</em></div
              >
              <div class="snapshot-row">
                <span>数据质量</span><em>{{ snapshot.qualityState ?? '--' }}</em>
              </div>
              <small v-if="snapshot.payload?.venueSnapshotAsOf" class="snapshot-note">
                交易所快照时间 {{ formatDateTime(snapshot.payload.venueSnapshotAsOf) }}
              </small>
              <small v-if="snapshot.derivedFrom === 'balance_snapshots'" class="snapshot-note">
                该批次未写入过程快照，此处取交易所账户余额序列中最接近的时间点（约 30 秒一条）。
              </small>
            </article>
          </div>

          <div class="panel-title"><h4>两腿执行明细</h4></div>
          <Table
            row-key="id"
            size="small"
            :columns="legColumns"
            :data-source="legRows"
            :pagination="false"
          >
            <template #bodyCell="{ column, record: leg }">
              <template v-if="column.key === 'role'">{{ legRoleLabel(leg.role) }}</template>
              <template v-else-if="column.key === 'side'">{{ directionLabel(leg.side) }}</template>
              <template v-else-if="column.key === 'status'">
                <Tag :color="statusColor(leg.status)">{{ statusLabel(leg.status) }}</Tag>
              </template>
              <template v-else-if="column.key === 'fees'">
                {{ formatAmount(leg.fees) }} {{ leg.feeCurrency ?? '' }}
                <Tooltip v-if="feeTooltip(leg)" :title="feeTooltip(leg)">
                  <span class="fee-multi">{{
                    leg.feeBreakdown?.length > 1 ? '多币种' : '折算'
                  }}</span>
                </Tooltip>
              </template>
            </template>
          </Table>

          <div class="panel-title"><h4>成交明细</h4></div>
          <div v-if="!fills.length" class="empty-hint">暂无成交记录。</div>
          <Table
            v-else
            row-key="id"
            size="small"
            :columns="fillColumns"
            :data-source="fills"
            :pagination="false"
            :scroll="{ x: 820 }"
          >
            <template #bodyCell="{ column, record: fill }">
              <template v-if="column.key === 'occurredAt'">{{
                formatDateTime(fill.occurred_at)
              }}</template>
              <template v-else-if="column.key === 'side'">{{ directionLabel(fill.side) }}</template>
              <template v-else-if="column.key === 'fee'">
                {{ formatAmount(fill.fee) }} {{ fill.fee_currency ?? '' }}
              </template>
            </template>
          </Table>

          <div class="panel-title"><h4>交易所订单</h4></div>
          <div v-if="!orders.length" class="empty-hint">暂无订单记录。</div>
          <Table
            v-else
            row-key="id"
            size="small"
            :columns="orderColumns"
            :data-source="orders"
            :pagination="false"
            :scroll="{ x: 900 }"
          >
            <template #bodyCell="{ column, record: order }">
              <template v-if="column.key === 'status'">
                <Tag :color="statusColor(order.status)">{{ statusLabel(order.status) }}</Tag>
              </template>
              <template v-else-if="column.key === 'side'">{{
                directionLabel(order.side)
              }}</template>
            </template>
          </Table>

          <ExecutionStepTimeline
            :timeline="timeline"
            :loading="query.isFetching.value"
            :trace-id="record.traceId"
            @refresh="reload"
          />
        </template>
      </Card>
    </div>
  </PageWrapper>
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import { useQuery } from '@tanstack/vue-query';
  import { ArrowLeftOutlined, ReloadOutlined } from '@ant-design/icons-vue';
  import { Alert, Button, Card, Space, Spin, Table, Tag, Tooltip } from 'ant-design-vue';
  import { PageWrapper } from '@/components/Page';
  import { strategyQueryClient, strategyQueryKey } from '@/api/platform/strategyQueries';
  import { getExecutionRecord } from '@/api/platform/executionRecords';
  import type { ExecutionFeeBreakdownEntry } from '@/api/platform/executionRecords';
  import ExecutionStepTimeline from '@/views/strategy/funding-carry/components/ExecutionStepTimeline.vue';

  defineOptions({ name: 'StrategyExecutionRecordDetail' });

  const route = useRoute();
  const router = useRouter();
  const recordId = computed(() => String(route.params.recordId ?? ''));

  const query = useQuery(
    {
      queryKey: computed(() => strategyQueryKey('execution-record', recordId.value)),
      queryFn: ({ signal }) => getExecutionRecord(recordId.value, signal),
      enabled: computed(() => !!recordId.value),
      refetchOnMount: 'always',
      staleTime: 0,
    },
    strategyQueryClient,
  );

  const detail = computed(() => query.data.value ?? null);
  const record = computed(() => detail.value?.record ?? null);
  const instruction = computed(() => detail.value?.instruction ?? null);
  const timeline = computed(() => detail.value?.timeline ?? null);
  const failureReason = computed(() => {
    const summary = timeline.value?.summary;
    return summary?.blockedStage &&
      ['ORDER_FINAL', 'ORDER_CROSS_SPREAD_GUARD'].includes(summary.blockedStage) &&
      summary.blockedReasonDetail
      ? summary.blockedReasonDetail
      : record.value?.failureReason;
  });
  // A declaration keeps `<T>` a type parameter list. As an arrow expression it
  // is ambiguous with JSX, which the lint parser enables for every `.vue` script
  // (most of them use `lang="tsx"`); the trailing-comma workaround then fights
  // prettier, which parses the same block without JSX.
  function asList<T>(value: T[] | null | undefined): T[] {
    return Array.isArray(value) ? value : [];
  }
  const accountSnapshots = computed(() => asList(detail.value?.accountSnapshots));
  const fills = computed(() => asList(detail.value?.fills));
  const orders = computed(() => asList(detail.value?.orders));
  const relatedRecord = computed(() => detail.value?.relatedRecord ?? null);

  const errorMessage = computed(() =>
    query.error.value
      ? query.error.value instanceof Error
        ? query.error.value.message
        : '执行记录加载失败'
      : '',
  );

  const headline = computed(() => {
    if (!record.value) return '执行记录';
    return `${actionLabel(record.value.action)} · ${record.value.primarySymbol ?? '--'}`;
  });

  const legRows = computed(() => {
    const details = record.value?.legDetails;
    if (!Array.isArray(details)) return [];
    return details.map((leg, index) => ({
      ...leg,
      id: leg.orderId ?? `${leg.role}-${index}`,
      requestedQuantity: leg.requestedQuantity,
    }));
  });

  const legColumns = [
    { title: '腿', key: 'role', width: 120 },
    { title: '标的', key: 'symbol', dataIndex: 'symbol', width: 110 },
    { title: '方向', key: 'side', width: 80 },
    { title: '请求数量', key: 'requestedQuantity', width: 120 },
    { title: '成交数量', key: 'filledQuantity', width: 120 },
    { title: '成交均价', key: 'averagePrice', width: 110 },
    { title: '手续费', key: 'fees', width: 100 },
    { title: '成交笔数', key: 'fillCount', width: 90 },
    { title: '状态', key: 'status', width: 110 },
    { title: '订单号', key: 'orderId', ellipsis: true },
  ];

  const fillColumns = [
    { title: '成交时间', key: 'occurredAt', width: 170 },
    { title: '标的', key: 'order_symbol', width: 110 },
    { title: '方向', key: 'side', width: 80 },
    { title: '数量', key: 'quantity', width: 120 },
    { title: '价格', key: 'price', width: 110 },
    { title: '手续费', key: 'fee', width: 120 },
    { title: '来源', key: 'source', width: 110 },
    { title: '交易所成交号', key: 'external_fill_id', ellipsis: true },
  ];

  const orderColumns = [
    { title: '标的', key: 'symbol', width: 110 },
    { title: '方向', key: 'side', width: 80 },
    { title: '类型', key: 'order_type', dataIndex: 'order_type', width: 100 },
    { title: '数量', key: 'quantity', dataIndex: 'quantity', width: 110 },
    { title: '状态', key: 'status', width: 110 },
    {
      title: '交易所订单号',
      key: 'external_order_id',
      dataIndex: 'external_order_id',
      width: 190,
      ellipsis: true,
    },
    { title: '本地订单号', key: 'id', dataIndex: 'id', ellipsis: true },
  ];

  const compliance = computed(() => detail.value?.compliance ?? null);
  const planLegRows = computed(() => asList(detail.value?.planLegs));
  const attemptRows = computed(() => asList(detail.value?.attempts));
  const releaseRows = computed(() => asList(detail.value?.spotReleases));

  const accounting = computed(() => detail.value?.accounting ?? null);
  const roundTrip = computed(() => accounting.value?.roundTrip ?? null);
  const bookRows = computed(() => {
    const block = accounting.value;
    if (!block) return [];
    return [block.perpetual, block.spot].filter((leg): leg is NonNullable<typeof leg> => !!leg);
  });

  const bookColumns = [
    { title: '腿', key: 'role', width: 90 },
    { title: '标的', key: 'symbol', width: 105 },
    { title: '方向', key: 'side', width: 70 },
    { title: '毛成交', key: 'grossQuantity', width: 160 },
    { title: '成交均价', key: 'averagePrice', width: 110 },
    { title: '毛名义', key: 'grossNotional', width: 110 },
    { title: '结算币手续费', key: 'quoteFee', width: 130 },
    { title: '基础币手续费', key: 'baseFee', width: 130 },
    { title: '净到账', key: 'netQuantity', width: 120 },
    { title: '全成本单价', key: 'allInUnitPrice', width: 120 },
    { title: '现金流', key: 'cashFlow', width: 140 },
    { title: '回执', key: 'feeComplete', width: 90 },
  ];

  const ledgerColumns = [
    { title: '#', key: 'sequence', width: 55 },
    { title: '阶段', key: 'phase', width: 80 },
    { title: '腿', key: 'leg', width: 80 },
    { title: '方向', key: 'side', width: 70 },
    { title: '数量', key: 'quantity', width: 175 },
    { title: '均价', key: 'averagePrice', width: 105 },
    { title: '名义', key: 'notional', width: 115 },
    { title: '结算费', key: 'quoteFee', width: 95 },
    { title: '现金流', key: 'cashFlow', width: 130 },
    { title: '全成本单价', key: 'allInUnitPrice', width: 125 },
  ];

  const planLegColumns = [
    { title: '腿', key: 'role', width: 110 },
    { title: '标的', key: 'symbol', width: 110 },
    { title: '方向', key: 'side', width: 70 },
    { title: '执行方式', key: 'policy', width: 110 },
    { title: '数量上限', key: 'maximumQuantity', width: 110 },
    { title: '限价', key: 'limitPrice', width: 100 },
    { title: '只减仓', key: 'reduceOnly', width: 80 },
    { title: '步长', key: 'quantityStep', width: 90 },
    { title: '价格最小变动', key: 'priceTick', width: 120 },
    { title: '最小量', key: 'minimumQuantity', width: 100 },
    { title: 'TTL(秒)', key: 'ttlSeconds', width: 90 },
    { title: '评估间隔(秒)', key: 'checkIntervalSeconds', width: 120 },
    { title: '最大改单', key: 'maxMutations', width: 90 },
    { title: '释放条件', key: 'releaseCondition', width: 150 },
    { title: '释放比例', key: 'releaseRatio', width: 110 },
  ];

  const attemptColumns = [
    { title: '序号', key: 'attemptNumber', width: 70 },
    { title: '创建时间', key: 'createdAt', width: 170 },
    { title: '限价', key: 'limitPrice', width: 110 },
    { title: '请求数量', key: 'requestedQuantity', width: 110 },
    { title: '成交数量', key: 'filledQuantity', width: 110 },
    { title: '成交均价', key: 'averagePrice', width: 110 },
    { title: '下单盘口(Bid/Ask)', key: 'quote', width: 170 },
    { title: '状态', key: 'status', width: 110 },
    { title: '撤单终态', key: 'cancel', width: 170 },
    { title: '订单号', key: 'orderId', width: 200, ellipsis: true },
  ];

  const releaseColumns = [
    { title: '子指令', key: 'childId', width: 180, ellipsis: true },
    { title: '创建时间', key: 'createdAt', width: 170 },
    { title: '永续累计成交', key: 'cumulativePerpetualFill', width: 130 },
    { title: '本次释放', key: 'releaseQuantity', width: 110 },
    { title: '现货累计', key: 'cumulativeSpotQuantity', width: 120 },
    { title: '现货成交量', key: 'filledQuantity', width: 110 },
    { title: '成交均价', key: 'averagePrice', width: 110 },
    { title: '状态', key: 'status', width: 100 },
    { title: '订单号', key: 'orderId', width: 200, ellipsis: true },
  ];

  const EXECUTION_POLICY_LABELS: Record<string, string> = {
    market: '市价',
    fok: '限价 FOK',
    post_only_chase: '挂单追价',
  };
  const CHECK_STATUS_LABELS: Record<string, string> = {
    pass: '通过',
    fail: '不通过',
    unverified: '待核实',
    not_applicable: '不适用',
  };
  const VERDICT_LABELS: Record<string, string> = {
    pass: '执行与冻结计划一致',
    fail: '发现偏离冻结计划',
    unverified: '部分证据缺失，结论待核实',
  };

  function executionPolicyLabel(value: unknown) {
    return EXECUTION_POLICY_LABELS[String(value)] ?? (value ? String(value) : '--');
  }

  function checkMark(status: string) {
    if (status === 'pass') return '✓';
    if (status === 'fail') return '✕';
    if (status === 'unverified') return '?';
    return '–';
  }

  function verdictLabel(verdict?: string) {
    return VERDICT_LABELS[verdict ?? ''] ?? '—';
  }

  function reload() {
    void query.refetch();
  }

  function goBack() {
    // Every record links here from the desk's order list; return to that list
    // rather than to the removed record page. A deep link without the origin
    // falls back to the order records section.
    const desk = typeof route.query.desk === 'string' ? route.query.desk : '';
    const tab = typeof route.query.tab === 'string' ? route.query.tab : '';
    void router.push({
      name: 'StrategyManagement',
      query: {
        ...(desk ? { desk } : {}),
        section: 'orders',
        ...(tab ? { recordTab: tab } : {}),
      },
    });
  }

  function openRelated(id: string) {
    void router.push({
      name: 'StrategyExecutionRecordDetail',
      params: { recordId: id },
      query: route.query,
    });
  }

  function formatDateTime(value: unknown) {
    if (!value) return '--';
    const parsed = new Date(String(value));
    return Number.isNaN(parsed.getTime())
      ? String(value)
      : parsed.toLocaleString('zh-CN', { hour12: false });
  }

  function formatAmount(value: unknown) {
    if (value == null || value === '') return '--';
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return String(value);
    // Base-asset fees (0.000001001 BTC) printed as "0.00" at four decimals and
    // looked like the leg had no fee at all.
    const digits = numeric !== 0 && Math.abs(numeric) < 0.01 ? 8 : 4;
    return numeric.toLocaleString('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: digits,
    });
  }

  function formatDuration(ms: number) {
    if (ms < 1000) return `${ms} ms`;
    if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
    return `${Math.floor(ms / 60_000)} min ${Math.round((ms % 60_000) / 1000)} s`;
  }

  const STRATEGY_LABELS: Record<string, string> = {
    funding_arbitrage: '资金套利',
    cross_venue_spread: '跨所价差',
    venue_sync: '交易所同步',
  };
  const ACTION_LABELS: Record<string, string> = {
    open: '开仓',
    close: '平仓',
    risk_disposition: '风险处置',
    external: '外部成交',
  };
  const STATUS_LABELS: Record<string, string> = {
    pending: '待执行',
    accepted: '已受理',
    executing: '执行中',
    partially_executed: '部分执行',
    partially_filled: '部分成交',
    filled: '已成交',
    hedged: '已对冲',
    completed: '已完成',
    failed: '失败',
    rejected: '已拒绝',
    manual_intervention: '需人工处理',
    canceled: '已取消',
  };
  const LEG_ROLE_LABELS: Record<string, string> = {
    spot_leg: '现货腿',
    perpetual_leg: '永续腿',
    spot: '现货',
    perpetual: '永续',
    bybit_leg: 'Bybit 腿',
    mt5_leg: 'MT5 腿',
    venue_order: '交易所订单',
  };
  const PHASE_LABELS: Record<string, string> = {
    pre_submit: '提交前',
    post_submit: '提交后',
    post_fill: '成交后',
    final: '终态',
  };
  const DIRECTION_LABELS: Record<string, string> = {
    long: '多头',
    short: '空头',
    buy: '买入',
    sell: '卖出',
  };

  function strategyLabel(key?: string | null) {
    return key ? STRATEGY_LABELS[key] ?? key : '--';
  }
  function actionLabel(action?: string | null) {
    return action ? ACTION_LABELS[action] ?? action : '--';
  }
  function statusLabel(status?: string | null) {
    return status ? STATUS_LABELS[status] ?? status : '--';
  }
  function statusColor(status?: string | null) {
    if (status === 'completed' || status === 'hedged' || status === 'filled') return 'green';
    if (status === 'failed' || status === 'rejected') return 'red';
    if (status === 'manual_intervention') return 'orange';
    if (status === 'executing' || status === 'accepted') return 'blue';
    return 'default';
  }
  function directionLabel(direction?: string | null) {
    if (!direction) return '--';
    return DIRECTION_LABELS[direction] ?? direction;
  }
  function legRoleLabel(role?: string | null) {
    if (!role) return '--';
    return LEG_ROLE_LABELS[role] ?? role;
  }
  function phaseLabel(phase?: string | null) {
    if (!phase) return '--';
    return PHASE_LABELS[phase] ?? phase;
  }

  function sideLabel(side?: string | null) {
    if (side === 'buy') return '买入';
    if (side === 'sell') return '卖出';
    return side ?? '--';
  }

  /** Chinese convention: money in is red, money out is green. */
  function cashClass(value?: string | null) {
    const amount = Number(value);
    if (!Number.isFinite(amount) || amount === 0) return '';
    return amount > 0 ? 'cash-in' : 'cash-out';
  }

  function fundingSourceLabel(source?: string) {
    switch (source) {
      case 'unsettled':
        return '待结算';
      case 'ambiguous':
        return '归属不明';
      case 'mixed_currency':
        return '多币种待拆';
      case 'unavailable':
        return '不可用';
      case 'venue_event':
        return '场馆事件';
      case 'financial_fact':
        return '财务事实';
      default:
        return '--';
    }
  }

  function pnlBasisLabel(basis?: string) {
    if (basis === 'complete') return '含资金费';
    if (basis === 'excludes_funding') return '未含资金费';
    if (basis === 'structural_gap') return '证据不全';
    return basis ?? '--';
  }

  /**
   * Per-currency receipts behind one fee number. A spot buy pays its fee in the
   * base asset, so the record values it at the fill price; the native receipt
   * stays visible here so it can be reconciled against the venue export.
   */
  function feeTooltip(row: {
    feeBreakdown?: ExecutionFeeBreakdownEntry[];
    feeCurrency?: string | null;
  }) {
    const items = row.feeBreakdown ?? [];
    if (!items.length) return '';
    return items
      .map((item) => {
        const native = `${item.currency} ${item.amount}`;
        if (!item.quoteAmount || item.quoteAmount === item.amount) return native;
        const converted = `${formatAmount(item.quoteAmount)} ${row.feeCurrency ?? ''}`.trim();
        return `${native} ≈ ${converted}${item.estimated ? '（按成交价折算）' : ''}`;
      })
      .join('；');
  }
</script>

<style scoped lang="less">
  .execution-record-detail {
    display: grid;
    gap: 12px;
  }

  .header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 16px;
  }

  .header__left {
    display: flex;
    gap: 12px;
    align-items: flex-start;
  }

  .header__title h3 {
    margin: 0;
    font-size: 18px;
    font-weight: 800;
  }

  .header__title p {
    margin: 4px 0 0;
    color: rgba(0, 0, 0, 0.45);
    font-size: 12px;
  }

  .failure-reason {
    margin: 0 0 12px;
    padding: 10px 12px;
    border: 1px solid #ffccc7;
    border-radius: 8px;
    background: #fff2f0;
    color: #cf1322;
    font-size: 13px;
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
    gap: 10px;
  }

  .cell {
    display: grid;
    gap: 4px;
    padding: 10px 12px;
    border: 1px solid rgba(0, 0, 0, 0.06);
    border-radius: 10px;
  }

  .cell span {
    color: rgba(0, 0, 0, 0.45);
    font-size: 12px;
  }

  .cell strong {
    font-size: 14px;
    font-variant-numeric: tabular-nums;
  }

  .related {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 12px;
    font-size: 13px;
  }

  .related span {
    color: rgba(0, 0, 0, 0.45);
  }

  .panel-title {
    margin: 20px 0 10px;
  }

  .panel-title h4 {
    margin: 0;
    font-size: 14px;
    font-weight: 800;
  }

  .snapshot-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 12px;
  }

  .snapshot-card {
    display: grid;
    gap: 6px;
    padding: 12px 14px;
    border: 1px solid rgba(0, 0, 0, 0.06);
    border-radius: 12px;
    background: #fafafa;
  }

  .snapshot-card header {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
  }

  .snapshot-card header small {
    color: rgba(0, 0, 0, 0.45);
  }

  .snapshot-row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 12px;
  }

  .snapshot-row span {
    color: rgba(0, 0, 0, 0.45);
  }

  .snapshot-row em {
    font-style: normal;
    font-variant-numeric: tabular-nums;
  }

  .snapshot-note {
    color: rgba(0, 0, 0, 0.35);
    font-size: 11px;
  }

  .fee-multi {
    margin-left: 4px;
    padding: 0 5px;
    border-radius: 8px;
    background: #f0f5ff;
    color: #2f54eb;
    font-size: 11px;
    cursor: help;
  }

  .empty-hint {
    padding: 12px 0;
    color: rgba(0, 0, 0, 0.45);
    font-size: 12px;
  }

  .detail-spin {
    display: block;
    margin: 40px auto;
  }

  .compliance-summary {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: baseline;
    padding: 10px 14px;
    border: 1px solid rgba(0, 0, 0, 0.08);
    border-radius: 8px;
    font-size: 13px;
  }

  .compliance-summary.is-pass {
    background: #f2fbf6;
    border-color: #b7e4c7;
    color: #1c7a4a;
  }

  .compliance-summary.is-fail {
    background: #fff4f4;
    border-color: #f3c2c2;
    color: #b02a2a;
  }

  .compliance-summary.is-unverified {
    background: #fffbe6;
    border-color: #ffe08a;
    color: #8a6100;
  }

  .compliance-summary em {
    margin-left: 6px;
    font-style: normal;
    opacity: 0.8;
  }

  .check-list {
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
    display: grid;
    gap: 6px;
  }

  .check-list li {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    padding: 8px 12px;
    border: 1px solid rgba(0, 0, 0, 0.06);
    border-radius: 8px;
    background: #fff;
  }

  .check-mark {
    flex: 0 0 auto;
    width: 18px;
    font-weight: 700;
    text-align: center;
  }

  .check-list li.is-pass .check-mark {
    color: #1c7a4a;
  }

  .check-list li.is-fail .check-mark {
    color: #b02a2a;
  }

  .check-list li.is-unverified .check-mark {
    color: #ad7b00;
  }

  .check-list li.is-not_applicable {
    opacity: 0.6;
  }

  .check-body {
    display: grid;
    gap: 2px;
  }

  .check-body strong {
    font-size: 13px;
    font-weight: 600;
  }

  .check-body small {
    color: rgba(0, 0, 0, 0.55);
    font-size: 12px;
  }

  .muted {
    color: rgba(0, 0, 0, 0.35);
  }

  /* Money in is red and money out is green, per the A-share convention. */
  .cash-in {
    color: #cf1322;
    font-weight: 600;
  }

  .cash-out {
    color: #389e0d;
    font-weight: 600;
  }

  .is-gap {
    color: #d46b08;
  }

  .book-table {
    margin: 4px 0 8px;
  }

  .book-note {
    margin: 6px 0 12px;
    color: rgba(0, 0, 0, 0.55);
    font-size: 12px;
    line-height: 1.7;
  }
</style>
