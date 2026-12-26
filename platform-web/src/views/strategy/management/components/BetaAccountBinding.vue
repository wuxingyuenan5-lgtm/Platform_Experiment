<template>
  <button type="button" class="bind-button" aria-haspopup="dialog" @click="open">
    <span aria-hidden="true">＋</span>绑定账户
  </button>
  <dialog ref="panel" aria-labelledby="beta-bind-title" @cancel="onCancel">
    <form @submit.prevent="bind">
      <h3 id="beta-bind-title">绑定 Bybit 只读账户</h3>
      <p v-if="!canBind">仅 CEO 和技术负责人可添加账户。你可以查看已绑定的账户。</p>
      <template v-else>
        <label for="beta-alias">账户别名</label>
        <input
          id="beta-alias"
          v-model="name"
          autocomplete="off"
          maxlength="18"
          placeholder="例如  趋势账户"
          :disabled="busy"
          required
          autofocus
        />
        <p>账户资金、损益和订单将单独展示。绑定后，有策略查看权限的用户均可查看。</p>
        <p v-if="busy" role="status"
          >请在本机弹出的“全球变量”窗口中完成校验或取消。窗口将在 3 分钟后关闭。</p
        >
        <p v-else
          >下一步在运行平台的 Windows 电脑上输入只读 API Key 和
          Secret。密钥保存在本机凭据管理器，请勿填入别名。</p
        >
        <p v-if="error" role="alert">{{ error }}</p>
      </template>
      <footer>
        <button type="button" :disabled="busy" @click="panel?.close()">{{
          canBind ? '取消' : '知道了'
        }}</button>
        <button v-if="canBind" type="submit" class="primary" :disabled="busy || !name.trim()">
          {{ busy ? '等待本机校验…' : '打开本机绑定窗口' }}
        </button>
      </footer>
    </form>
  </dialog>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';
  import { isAxiosError } from 'axios';
  import { message } from 'ant-design-vue';
  import { hasPermission } from '@/access/userAccess';
  import { bindBetaMonitor } from '@/api/platform/trading';
  import { useUserStore } from '@/store/modules/user';

  const emit = defineEmits<{ (e: 'bound', accountId: string): void }>();
  const user = useUserStore();
  const canBind = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'settings.write'),
  );
  const panel = ref<HTMLDialogElement>();
  const name = ref('');
  const busy = ref(false);
  const error = ref('');

  function open() {
    error.value = '';
    name.value = '';
    panel.value?.showModal();
  }
  function onCancel(event: Event) {
    if (busy.value) event.preventDefault();
  }
  async function bind() {
    if (!canBind.value || busy.value) return;
    const alias = name.value.trim();
    if (!/^[\p{Script=Han}a-zA-Z0-9 _-]{1,18}$/u.test(alias)) {
      error.value = '别名限 1 至 18 个汉字、字母、数字、空格、下划线或短横线';
      return;
    }
    busy.value = true;
    error.value = '';
    try {
      const result = await bindBetaMonitor(alias);
      panel.value?.close();
      emit('bound', result.accountId);
      message.success('已绑定 ' + result.accountCode + '，正在等待首次同步');
    } catch (e) {
      const detail = isAxiosError(e) ? e.response?.data?.detail : null;
      error.value = typeof detail === 'string' ? detail : '未能确认绑定结果，请刷新账户列表后重试';
    } finally {
      busy.value = false;
    }
  }
</script>

<style scoped lang="less">
  button,
  input {
    min-height: var(--strategy-control-height);
    padding: 0 12px;
    border: 1px solid var(--strategy-border-strong);
    border-radius: 7px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font: inherit;
    font-size: 13px;
  }

  button {
    white-space: nowrap;
    cursor: pointer;
  }

  button:disabled {
    opacity: 0.55;
    cursor: default;
  }

  .bind-button {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-weight: 600;
  }

  button:hover:not(:disabled) {
    border-color: #5287ba;
  }

  .primary {
    border-color: #235d96;
    background: #235d96;
    color: white;
  }

  dialog {
    width: min(430px, calc(100vw - 32px));
    margin: auto;
    padding: 22px;
    border: 1px solid var(--strategy-border);
    border-radius: 14px;
    background: var(--strategy-surface);
    box-shadow: var(--strategy-shadow);
    color: var(--strategy-text-1);
  }

  dialog::backdrop {
    background: rgb(15 28 44 / 38%);
  }

  h3 {
    margin: 0 0 18px;
    color: inherit;
    font-size: 17px;
  }

  label {
    font-size: 13px;
    font-weight: 600;
  }

  input {
    display: block;
    width: 100%;
    margin: 6px 0 12px;
  }

  p {
    margin: 8px 0;
    color: var(--strategy-text-2);
    font-size: 13px;
    line-height: 1.65;
  }

  [role='alert'] {
    color: var(--strategy-danger);
  }

  footer {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 20px;
  }
</style>
