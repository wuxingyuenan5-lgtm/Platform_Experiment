import { computed } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import { getFundingPositionGroups } from '@/api/platform/fundingWorkspace';
import { strategyQueryClient, strategyQueryKey } from '@/api/platform/strategyQueries';

export function useActiveFundingGroups() {
  const query = useQuery(
    {
      queryKey: computed(() => strategyQueryKey('funding', 'position-groups', 'active')),
      queryFn: ({ signal }) => getFundingPositionGroups('active', signal),
      enabled: false,
    },
    strategyQueryClient,
  );
  return {
    fundingGroups: computed(() => query.data.value ?? []),
    fundingGroupsLoaded: query.isSuccess,
    fundingGroupsError: computed(() =>
      query.isError.value ? '资费组合状态暂不可用，请刷新核对。' : '',
    ),
    refreshFundingGroups: () => query.refetch({ cancelRefetch: true }),
  };
}
