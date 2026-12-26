import { buildTradeRecords, recordTime } from './strategyTradeRecords';
import { computed, onBeforeUnmount, reactive, type ComputedRef } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { isAxiosError } from 'axios';
import { nativeAmount, settlementLabel } from './strategyRecordPresentation';
import { useQueries, useQuery } from '@tanstack/vue-query';
import {
  strategyQueryClient,
  strategyQueryKey,
  strategySession,
} from '@/api/platform/strategyQueries';
import {
  accountCapitalProfile,
  accountState,
  financialProfile,
  money,
} from './strategyFinancialPresentation';

import { getStrategyAccountBindings, getStrategyAccountSnapshot } from '@/api/platform/trading';
import type { StrategyAccountSnapshotResult } from '@/api/platform/trading.types';
import { strategyRegistryMap } from '@/views/strategy/shared/strategyRegistry';
import type {
  StrategyCapitalProfile,
  StrategyDeskKey,
  StrategyOrderProfile,
  StrategyPnlProfile,
  StrategyTableSection,
} from '@/data/sample/strategy';

type AccountStrategyDesk = 'funding' | 'dip' | 'shortLineTraderL' | 'shortLineTraderW';

const instanceIds: Record<AccountStrategyDesk, string> = {
  funding: 'strategy_funding_arbitrage_instance_default',
  dip: 'strategy_bottom_fishing_instance_default',
  shortLineTraderL: 'strategy_short_term_l_instance_default',
  shortLineTraderW: 'strategy_short_term_w_instance_default',
};

const labels: Record<AccountStrategyDesk, string> = {
  funding: '资费套利',
  dip: strategyRegistryMap.dip.name,
  shortLineTraderL: '短线交易员 WW',
  shortLineTraderW: '短线交易员 BL',
};

function accountDesk(key: StrategyDeskKey): key is AccountStrategyDesk {
  return key in instanceIds;
}

function orderProfile(
  desk: AccountStrategyDesk,
  snapshot: StrategyAccountSnapshotResult | null,
): StrategyOrderProfile {
  const records = buildTradeRecords(
    snapshot?.orders || [],
    snapshot?.fills || [],
    snapshot?.economicEvents || [],
  );
  if (snapshot && snapshot.fillsTotal > snapshot.fills.length) {
    records.fills.description += ` 当前载入最近 ${snapshot.fills.length} / ${snapshot.fillsTotal} 条成交。`;
    records.activity.description += ' 汇总范围为当前已载入的委托和成交。';
  }
  const tables: Record<string, StrategyTableSection> = {
    positions: {
      columns: [
        { key: 'instrumentId', label: '标的' },
        { key: 'quantity', label: '净持仓' },
        { key: 'averagePrice', label: '均价' },
        { key: 'currentPrice', label: '当前价格' },
        { key: 'unrealizedPnl', label: '浮盈亏' },
        { key: 'takeProfitPrice', label: '止盈' },
        { key: 'stopLossPrice', label: '止损' },
        { key: 'liquidationPrice', label: '强平价' },
        { key: 'swap', label: '库存费' },
      ],
      rows: (snapshot?.positions || []).map((position) => ({
        instrumentId: position.symbol || position.instrumentId,
        currentPrice: position.currentPrice || '--',
        unrealizedPnl: money(position.unrealizedPnl, position.currency || ''),
        takeProfitPrice: position.takeProfitPrice || '--',
        stopLossPrice: position.stopLossPrice || '--',
        liquidationPrice: position.liquidationPrice || '--',
        swap: money(position.swap, position.currency || ''),
        quantity: position.netQuantity,
        averagePrice: position.averagePrice || '--',
      })),
    },
    activity: records.activity,
    orders: records.orders,
    fills: records.fills,
    settlements: {
      columns: [
        { key: 'eventId', label: '流水ID' },
        { key: 'orderId', label: '订单ID' },
        { key: 'instructionId', label: '指令ID' },
        { key: 'time', label: '结算时间' },
        { key: 'kind', label: '类型' },
        { key: 'symbol', label: '标的' },
        { key: 'amount', label: '原币收支' },
        { key: 'source', label: '来源' },
      ],
      rows: (snapshot?.economicEvents ?? []).map((event) => ({
        eventId: event.externalEventId,
        orderId: event.orderId || '--',
        instructionId: event.instructionId || '--',
        source: event.source || '--',
        time: recordTime(event.occurredAt),
        kind: settlementLabel(event.eventType),
        symbol: event.symbol || '--',
        amount: nativeAmount(event.amount, event.currency),
      })),
    },
  };
  for (const section of Object.values(tables)) {
    if (snapshot?.snapshotScope === 'account') {
      section.description = `账户监控记录。${section.description || ''}`;
    }
    if (!snapshot?.accountId) section.emptyMessage = accountState(snapshot);
    if (snapshot?.isStale)
      section.description = `${accountState(snapshot)}。${section.description || ''}`;
  }
  return {
    label: `${labels[desk]}订单信息`,
    tabs: [
      { key: 'positions', label: '当前持仓' },
      { key: 'activity', label: '开平记录' },
      { key: 'fills', label: '逐笔成交' },
      {
        key: 'orders',
        label: `委托明细（最近 ${snapshot?.orders.length ?? 0} / ${snapshot?.ordersTotal ?? 0}）`,
      },
      {
        key: 'settlements',
        label: snapshot?.snapshotScope === 'strategy' ? '策略结算流水' : '结算流水',
      },
    ],
    tables,
  };
}

function distributionPositions(
  snapshot: StrategyAccountSnapshotResult | undefined,
): StrategyAccountSnapshotResult['positions'] {
  // The catalog read model already projects Funding strategy positions into
  // the snapshot. Finance history is not a second current-position source.
  return snapshot?.positions ?? [];
}

export function useBetaAccounts(active: ComputedRef<boolean>) {
  const route = useRoute();
  const router = useRouter();
  const bindings = useQuery(
    {
      queryKey: computed(() => strategyQueryKey('account-bindings', instanceIds.dip)),
      queryFn: () => getStrategyAccountBindings(instanceIds.dip),
      enabled: computed(() => active.value && !!strategySession.value.userId),
      refetchInterval: 30_000,
    },
    strategyQueryClient,
  );
  const accounts = computed(() => {
    const eligible = (bindings.data.value || []).filter(
      (b) => b.status === 'active' && b.capability === 'read_only' && b.role !== 'local_test',
    );
    return eligible
      .sort((a, b) => Number(b.role === 'primary') - Number(a.role === 'primary'))
      .filter((b, i, all) => all.findIndex((a) => a.accountId === b.accountId) === i);
  });
  const accountId = computed({
    get: () => {
      const requested = route.query.betaAccount;
      if (!requested) return accounts.value[0]?.accountId;
      return accounts.value.find((b) => b.accountId === requested)?.accountId;
    },
    set: (id: string | undefined) => {
      if (!accounts.value.some((b) => b.accountId === id)) return;
      void router.replace({ query: { ...route.query, betaAccount: id } });
    },
  });
  const message = computed(() => {
    if (bindings.isError.value) return '贝塔账户列表加载失败，请刷新重试';
    if (!bindings.data.value) return '正在读取贝塔账户…';
    if (!accounts.value.length) return '贝塔暂无可用的只读账户';
    return accountId.value ? '' : '原账户已不可用，请重新选择贝塔账户';
  });
  return { accounts, accountId, message, reload: bindings.refetch };
}

export function useStrategyAccountSnapshots(betaAccountId: ComputedRef<string | undefined>) {
  const detailsModes = reactive<Record<AccountStrategyDesk, boolean>>({
    funding: false,
    dip: false,
    shortLineTraderL: false,
    shortLineTraderW: false,
  });
  let disposed = false;
  const desks = Object.keys(instanceIds) as AccountStrategyDesk[];
  function snapshotOptions(desk: AccountStrategyDesk) {
    const includeDetails = detailsModes[desk];
    const accountId = desk === 'dip' ? betaAccountId.value : undefined;
    return {
      queryKey: strategyQueryKey(
        'account-snapshot',
        instanceIds[desk],
        includeDetails ? 'full' : 'summary',
        ...(desk === 'dip' ? [accountId] : []),
      ),
      queryFn: async ({ signal }: { signal: AbortSignal }) => {
        const data = await getStrategyAccountSnapshot(instanceIds[desk], accountId, signal, {
          includeDetails,
        });
        if (desk === 'dip' && (!accountId || data.accountId !== accountId)) {
          throw new Error('贝塔账户与返回数据不一致');
        }
        return data;
      },
      // A first request for an account's detail projection can return Retry-After: 2.
      retry: (count: number, error: unknown) =>
        desk === 'dip' &&
        count < 3 &&
        isAxiosError(error) &&
        error.response?.status === 503 &&
        error.response.headers['retry-after'] === '2',
      retryDelay: 2000,
    };
  }
  const queries = useQueries(
    {
      queries: computed(() => desks.map((desk) => ({ ...snapshotOptions(desk), enabled: false }))),
    },
    strategyQueryClient,
  );
  const snapshots = computed(
    () =>
      Object.fromEntries(
        queries.value.map((query, index) => [
          desks[index],
          desks[index] === 'dip' && query.data?.accountId !== betaAccountId.value
            ? undefined
            : query.data && (query.isError ? { ...query.data, isStale: true } : query.data),
        ]),
      ) as Partial<Record<AccountStrategyDesk, StrategyAccountSnapshotResult>>,
  );
  const errors = computed(
    () =>
      Object.fromEntries(
        queries.value.map((query, index) => [
          desks[index],
          query.isError ? '账户数据加载失败，连接状态待核验' : '',
        ]),
      ) as Partial<Record<AccountStrategyDesk, string>>,
  );
  async function refresh(
    desk?: StrategyDeskKey,
    section: 'pnl' | 'capital' | 'orders' = 'capital',
  ) {
    if (disposed) return;
    const keys = desk && accountDesk(desk) ? [desk] : desks;
    keys.forEach((key) => {
      detailsModes[key] = section !== 'capital';
    });
    await Promise.allSettled(
      keys
        .filter((key) => key !== 'dip' || betaAccountId.value)
        .map((key) => strategyQueryClient.fetchQuery(snapshotOptions(key))),
    );
  }

  onBeforeUnmount(() => {
    disposed = true;
  });

  return {
    refresh,
    errors,
    paused: computed(() =>
      Object.fromEntries(
        desks.map((desk) => [desk, snapshots.value[desk]?.syncStatus === 'paused']),
      ),
    ),
    financialSyncFailures: computed(
      () =>
        Object.fromEntries(
          desks.map((desk) => [desk, snapshots.value[desk]?.financialSyncStatus === 'failed']),
        ) as Record<AccountStrategyDesk, boolean>,
    ),
    loading: computed(
      () =>
        Object.fromEntries(
          queries.value.map((query, index) => [desks[index], query.isFetching]),
        ) as Record<AccountStrategyDesk, boolean>,
    ),
    pnlProfiles: computed(
      () =>
        Object.fromEntries(
          (Object.keys(instanceIds) as AccountStrategyDesk[]).map((desk) => [
            desk,
            financialProfile(
              `${labels[desk]}损益`,
              snapshots.value[desk]?.finance || null,
              errors.value[desk] || accountState(snapshots.value[desk] || null),
              desk === 'funding' ? 'funding' : undefined,
              {
                positions: distributionPositions(snapshots.value[desk]),
                positionValue: snapshots.value[desk]?.positionValue ?? null,
                positionValueNet: snapshots.value[desk]?.positionValueNet ?? null,
                dailyPnl: snapshots.value[desk]?.dailyPnl ?? [],
                strategyDailyPnl:
                  snapshots.value[desk]?.strategyDailyPnl ??
                  snapshots.value[desk]?.finance?.strategyDailyPnl ??
                  [],
              },
            ),
          ]),
        ) as Record<AccountStrategyDesk, StrategyPnlProfile>,
    ),
    capitalProfiles: computed(
      () =>
        Object.fromEntries(
          (Object.keys(instanceIds) as AccountStrategyDesk[]).map((desk) => {
            const snapshot = snapshots.value[desk];
            const capitalSnapshot = snapshot
              ? { ...snapshot, positions: distributionPositions(snapshot) }
              : null;
            return [
              desk,
              accountCapitalProfile(
                labels[desk],
                capitalSnapshot,
                errors.value[desk],
                strategyRegistryMap[desk].category,
              ),
            ];
          }),
        ) as Record<AccountStrategyDesk, StrategyCapitalProfile>,
    ),
    orderProfiles: computed(
      () =>
        Object.fromEntries(
          (Object.keys(instanceIds) as AccountStrategyDesk[]).map((desk) => [
            desk,
            orderProfile(desk, snapshots.value[desk] || null),
          ]),
        ) as Record<AccountStrategyDesk, StrategyOrderProfile>,
    ),
    isAccountStrategy: accountDesk,
  };
}
