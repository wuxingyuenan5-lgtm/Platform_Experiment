<template>
  <Modal
    :open="open"
    title="人工处置批次"
    width="920px"
    :footer="null"
    @cancel="emit('update:open', false)"
  >
    <Alert
      type="warning"
      show-icon
      class="release-intro"
      message="解除不会平掉任何持仓，只是把卡住的批次收尾"
      description="批次停在人工处置时会一直占用账户与标的锁、以及余额预留，同账户同标的的后续批次全部排队。解除前系统会重新核验两腿敞口、在途订单、现货释放与场馆净持仓，只有证据通过才放行。"
    />

    <div class="release-toolbar">
      <span class="release-count">当前待处理 {{ batches.length }} 个</span>
      <Button size="small" :loading="loading" @click="load">刷新</Button>
    </div>

    <Alert v-if="loadError" type="error" show-icon :message="loadError" class="release-error" />

    <Table
      row-key="batchId"
      size="small"
      :columns="columns"
      :data-source="batches"
      :loading="loading"
      :pagination="false"
      :locale="{ emptyText: '没有卡住的人工处置批次' }"
    >
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'batchId'">
          <div class="cell-batch">{{ shortId(record.batchId) }}</div>
          <small class="cell-sub">{{ formatDateTime(record.createdAt) }}</small>
        </template>
        <template v-else-if="column.key === 'strategyKey'">
          <div>{{ record.strategyKey ?? '--' }}</div>
          <small class="cell-sub">{{ record.accountId ?? '--' }}</small>
        </template>
        <template v-else-if="column.key === 'blockers'">
          <template v-if="record.blockers.length">
            <Tooltip
              v-for="code in record.blockers"
              :key="code"
              :title="BLOCKER_LABELS[code]?.hint ?? code"
            >
              <Tag color="orange" class="blocker-tag">{{ blockerLabel(code) }}</Tag>
            </Tooltip>
          </template>
          <Tag v-else color="green">证据通过，可直接解除</Tag>
        </template>
        <template v-else-if="column.key === 'failureReason'">
          <span class="cell-reason">{{ record.failureReason ?? '--' }}</span>
        </template>
        <template v-else-if="column.key === 'action'">
          <Button type="link" size="small" @click="startRelease(rowOf(record))">解除</Button>
        </template>
      </template>
    </Table>

    <div class="release-evidence" v-if="selected">
      <h4>解除批次 {{ shortId(selected.batchId) }}</h4>
      <div class="evidence-grid">
        <div>
          <span>残留敞口</span>
          <strong>{{ evidenceText('residualExposure') }}</strong>
        </div>
        <div>
          <span>证据质量</span>
          <strong>{{ evidenceText('exposureQuality') }}</strong>
        </div>
        <div>
          <span>步长尾差容差</span>
          <strong>{{ evidenceText('stepRemainderTolerance') }}</strong>
        </div>
        <div>
          <span>在途订单</span>
          <strong>{{ (selected.evidence.workingOrders ?? []).length }} 笔</strong>
        </div>
        <div>
          <span>待完成现货释放</span>
          <strong>{{ (selected.evidence.pendingReleases ?? []).length }} 条</strong>
        </div>
        <div>
          <span>场馆净持仓</span>
          <strong>{{ venueText }}</strong>
        </div>
      </div>

      <label class="release-field">
        <span>解除原因（至少 4 个字符，会写入审计）</span>
        <Textarea
          v-model:value="reason"
          :rows="3"
          :maxlength="500"
          show-count
          placeholder="例如：追价三次全部撤销、两腿零成交，已核对场馆无持仓"
        />
      </label>

      <Checkbox v-if="needsVenueAck" v-model:checked="acknowledgeVenue">
        场馆当前不可达，我确认按已核验的本地证据解除
      </Checkbox>

      <Alert
        v-if="submitError"
        type="error"
        show-icon
        :message="submitError"
        class="release-error"
      />

      <div class="release-actions">
        <Button @click="selected = null">取消</Button>
        <Button type="primary" danger :loading="submitting" :disabled="!canSubmit" @click="submit">
          确认解除
        </Button>
      </div>
    </div>
  </Modal>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import {
    Alert,
    Button,
    Checkbox,
    Input,
    Modal,
    Table,
    Tag,
    Tooltip,
    message,
  } from 'ant-design-vue';
  import {
    BLOCKER_LABELS,
    describeReleaseError,
    listManualInterventionBatches,
    releaseManualBatch,
    type ManualInterventionBatch,
  } from '@/api/platform/executionRecords';

  const Textarea = Input.TextArea;

  const props = defineProps<{
    open: boolean;
    /** Open the release form directly for this batch (record clicked in the table). */
    focusBatchId?: string | null;
  }>();

  const emit = defineEmits<{
    (event: 'update:open', value: boolean): void;
    (event: 'released', batchId: string): void;
  }>();

  const batches = ref<ManualInterventionBatch[]>([]);
  const loading = ref(false);
  const loadError = ref('');
  const selected = ref<ManualInterventionBatch | null>(null);
  const reason = ref('');
  const acknowledgeVenue = ref(false);
  const submitting = ref(false);
  const submitError = ref('');

  const columns = [
    { title: '批次', key: 'batchId', width: 210 },
    { title: '策略 / 账户', key: 'strategyKey', width: 200 },
    { title: '阻断项', key: 'blockers', width: 260 },
    { title: '失败原因', key: 'failureReason' },
    { title: '操作', key: 'action', width: 80, fixed: 'right' as const },
  ];

  const needsVenueAck = computed(() => !!selected.value?.blockers.includes('venue_unverified'));
  const canSubmit = computed(
    () => reason.value.trim().length >= 4 && (!needsVenueAck.value || acknowledgeVenue.value),
  );

  const venueText = computed(() => {
    const evidence = selected.value?.evidence ?? {};
    if (!evidence.venueChecked) return '未核验';
    if (evidence.venuePerpetualFlat === true) return '已确认平掉';
    if (evidence.venuePerpetualFlat === false) return '仍有持仓';
    return '无法读取';
  });

  watch(
    () => props.open,
    (isOpen) => {
      if (!isOpen) {
        selected.value = null;
        return;
      }
      void load();
    },
    { immediate: true },
  );

  async function load() {
    loading.value = true;
    loadError.value = '';
    try {
      batches.value = await listManualInterventionBatches();
      if (props.focusBatchId) {
        const target = batches.value.find((item) => item.batchId === props.focusBatchId);
        if (target) startRelease(target);
      }
    } catch (error) {
      loadError.value = describeReleaseError(error);
    } finally {
      loading.value = false;
    }
  }

  /** The table slot hands back an untyped row; this table is fed only by the list call. */
  function rowOf(record: Record<string, any>) {
    return record as unknown as ManualInterventionBatch;
  }

  function startRelease(batch: ManualInterventionBatch) {
    selected.value = batch;
    reason.value = '';
    acknowledgeVenue.value = false;
    submitError.value = '';
  }

  async function submit() {
    if (!selected.value || !canSubmit.value) return;
    submitting.value = true;
    submitError.value = '';
    try {
      const result = await releaseManualBatch(
        selected.value.batchId,
        reason.value.trim(),
        acknowledgeVenue.value,
      );
      if (result.alreadyReleased) {
        message.info('该批次此前已解除，未再做任何改动');
      } else {
        message.success(
          `已解除：释放 ${result.releasedClaims} 条资源占用、${result.releasedReservations} 条余额预留`,
        );
      }
      const releasedId = result.batchId;
      selected.value = null;
      await load();
      emit('released', releasedId);
    } catch (error) {
      submitError.value = describeReleaseError(error);
    } finally {
      submitting.value = false;
    }
  }

  function blockerLabel(code: string) {
    return BLOCKER_LABELS[code]?.label ?? code;
  }

  function evidenceText(key: string) {
    const value = selected.value?.evidence?.[key];
    return value == null ? '--' : String(value);
  }

  function shortId(value: string) {
    return value.length > 12 ? `${value.slice(0, 8)}…${value.slice(-4)}` : value;
  }

  function formatDateTime(value: unknown) {
    if (!value) return '--';
    const parsed = new Date(String(value));
    return Number.isNaN(parsed.getTime())
      ? String(value)
      : parsed.toLocaleString('zh-CN', { hour12: false });
  }
</script>

<style scoped lang="less">
  .release-intro {
    margin-bottom: 12px;
  }

  .release-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }

  .release-count {
    color: rgba(0, 0, 0, 0.65);
    font-size: 13px;
    font-weight: 600;
  }

  .release-error {
    margin-bottom: 12px;
  }

  .cell-batch {
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }

  .cell-sub {
    color: rgba(0, 0, 0, 0.45);
    font-size: 12px;
  }

  .cell-reason {
    display: inline-block;
    max-width: 320px;
    color: rgba(0, 0, 0, 0.65);
    font-size: 12px;
    word-break: break-all;
  }

  .blocker-tag {
    margin-bottom: 4px;
    cursor: help;
  }

  .release-evidence {
    margin-top: 16px;
    padding: 16px;
    border: 1px solid #ffe7ba;
    border-radius: 10px;
    background: #fffbf2;
  }

  .release-evidence h4 {
    margin: 0 0 12px;
    font-size: 14px;
    font-weight: 700;
  }

  .evidence-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 14px;
  }

  .evidence-grid div {
    padding: 8px 10px;
    border-radius: 8px;
    background: #fff;
  }

  .evidence-grid span {
    display: block;
    margin-bottom: 4px;
    color: rgba(0, 0, 0, 0.45);
    font-size: 12px;
  }

  .evidence-grid strong {
    font-size: 14px;
    font-variant-numeric: tabular-nums;
  }

  .release-field {
    display: block;
    margin-bottom: 10px;
  }

  .release-field > span {
    display: block;
    margin-bottom: 6px;
    color: rgba(0, 0, 0, 0.65);
    font-size: 13px;
    font-weight: 600;
  }

  .release-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 14px;
  }

  @media (max-width: 768px) {
    .evidence-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
