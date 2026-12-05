<template>
  <section class="page" data-module="propaganda_delivery">
    <header class="page-head">
      <div>
        <h2>宣传送达</h2>
        <p class="page-desc">
          按村组 + 禁火令版本定位待送任务；旧令撤回通知、相近名称村组不会混入。
          同村组同版本只允许一张在途送达单，刷新或换人重派只做核对。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-reissue" type="button" @click="openReissue">
          续派送达单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">待送任务</span>
        <strong class="stat-value" data-testid="stat-pending">{{ pending.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">在途送达单</span>
        <strong class="stat-value" data-testid="stat-transit">{{ transitCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已送达（有效签收）</span>
        <strong class="stat-value" data-testid="stat-done">{{ doneCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">旧令待处理</span>
        <strong class="stat-value" data-testid="stat-old-paper">{{ oldPaper.length }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="loadPending">
      <label class="filter-item">
        <span>村组</span>
        <input v-model="village" data-testid="filter-village" placeholder="按村组精确定位，如 松坪村" />
      </label>
      <label class="filter-item">
        <span>令号</span>
        <input v-model="banNo" data-testid="filter-ban" placeholder="如 禁火令-2026-001-新" />
      </label>
      <label class="filter-item">
        <span>版本</span>
        <input v-model="version" data-testid="filter-version" placeholder="如 V2" />
      </label>
      <label class="filter-item">
        <span>执行人</span>
        <input v-model="executorFilter" data-testid="filter-executor" placeholder="按执行人" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="refresh" type="button" @click="loadPending">
        刷新待送
      </button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <h3 class="section-title">待送任务</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>村组</th><th>令号</th><th>版本</th><th>任务编号</th><th>执行人</th>
          <th>当前状态</th><th>原件状态</th><th>能否派单</th><th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in pending"
          :key="String(row.id)"
          :data-testid="`pending-row-${row.id}`"
          :data-dispatchable="row['可派单'] ? 'true' : 'false'"
        >
          <td>{{ row['村组'] }}</td>
          <td>{{ row['令号'] }}</td>
          <td>{{ row['版本'] }}</td>
          <td>{{ row['任务编号'] || '—' }}</td>
          <td>{{ row['执行人'] || '—' }}</td>
          <td>{{ row['status'] }}</td>
          <td>{{ row['原件状态'] }}</td>
          <td>
            <span v-if="row['可派单']" class="badge ok">可派单</span>
            <span v-else class="badge warn" :title="String(row['不可派单原因'] || '')">
              不可派单：{{ row['不可派单原因'] }}
            </span>
          </td>
          <td class="row-actions">
            <button
              v-for="action in pendingActions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="applyDeliveryAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!pending.length">
          <td colspan="9" class="empty-state">没有匹配的待送任务，可调整村组或版本条件</td>
        </tr>
      </tbody>
    </table></div>

    <h3 class="section-title">旧纸件回收与新版传达接手</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>任务编号</th><th>村组</th><th>令号</th><th>执行人</th><th>原件状态</th><th>旧令是否有效</th><th>待处理</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in oldPaper" :key="String(row.id)" :data-testid="`old-paper-row-${row.id}`">
          <td>{{ row['任务编号'] }}</td>
          <td>{{ row['村组'] }}</td>
          <td>{{ row['令号'] }}</td>
          <td>{{ row['执行人'] }}</td>
          <td>{{ row['原件状态'] }}</td>
          <td>{{ row['旧令仍有效'] ? '仍有效' : '已失效' }}</td>
          <td>{{ row['待处理'] }}<span v-if="row['处理原因']" class="muted">（{{ row['处理原因'] }}）</span></td>
          <td class="row-actions">
            <button class="link" type="button" @click="askReturn(row)">交回原件</button>
            <button class="link" type="button" @click="askReport(row)">报告实际送达</button>
          </td>
        </tr>
        <tr v-if="!oldPaper.length">
          <td colspan="8" class="empty-state">没有滞留在外勤手里的原纸件</td>
        </tr>
      </tbody>
    </table></div>

    <h3 class="section-title">送达结果追溯</h3>
    <form class="filter-bar" @submit.prevent="loadTrace">
      <label class="filter-item">
        <span>原令号</span>
        <input v-model="traceBan" data-testid="trace-ban" placeholder="按原令号追查" />
      </label>
      <label class="filter-item">
        <span>执行人</span>
        <input v-model="traceExecutor" data-testid="trace-executor" placeholder="按执行人追查" />
      </label>
      <label class="filter-item">
        <span>签收日期</span>
        <input v-model="traceDate" data-testid="trace-date" placeholder="如 2026-10-21" />
      </label>
      <button class="btn" data-testid="trace-query" type="submit">追查</button>
    </form>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>任务编号</th><th>村组</th><th>原令号</th><th>版本</th><th>执行人</th><th>签收日期</th><th>结果</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in traceRows" :key="String(row.id)" :data-testid="`trace-row-${row.id}`">
          <td>{{ row['任务编号'] }}</td>
          <td>{{ row['村组'] }}</td>
          <td>{{ row['令号'] }}</td>
          <td>{{ row['版本'] }}</td>
          <td>{{ row['执行人'] }}</td>
          <td>{{ row['签收日期'] || '—' }}</td>
          <td>
            <span v-if="row['有效送达']" class="badge ok">有效送达</span>
            <span v-else class="badge warn">{{ row['status'] }}（不计入新令）</span>
          </td>
        </tr>
        <tr v-if="!traceRows.length">
          <td colspan="7" class="empty-state">输入原令号、执行人或签收日期后追查</td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showReissue" class="modal-backdrop" data-testid="reissue-modal">
      <form class="modal" @submit.prevent="submitReissue">
        <h3>续派送达单</h3>
        <p class="muted">
          同村组同版本已有在途单时只做核对、不重复签发；旧纸件在外勤手里时须先交回或补报。
        </p>
        <label class="create-field">
          <span>村组</span>
          <input v-model="reissueValues['村组']" data-testid="reissue-village" required />
        </label>
        <label class="create-field">
          <span>执行人</span>
          <input v-model="reissueValues['执行人']" data-testid="reissue-executor" required />
        </label>
        <label class="create-field">
          <span>令号（留空则取当前仍有权传达的新令）</span>
          <input v-model="reissueValues['令号']" data-testid="reissue-ban" />
        </label>
        <label class="create-field">
          <span>版本</span>
          <input v-model="reissueValues['版本']" data-testid="reissue-version" />
        </label>
        <label class="create-field">
          <span>旧件处理</span>
          <select v-model="reissueValues['旧件处理']" data-testid="reissue-old">
            <option value="">无旧件 / 不处理</option>
            <option value="交回">交回原件</option>
            <option value="补报">报告实际送达</option>
          </select>
        </label>
        <label v-if="reissueValues['旧件处理'] === '交回'" class="create-field">
          <span>原件回收人</span>
          <input v-model="reissueValues['原件回收人']" data-testid="reissue-receiver" />
        </label>
        <label v-if="reissueValues['旧件处理'] === '补报'" class="create-field">
          <span>签收日期</span>
          <input v-model="reissueValues['签收日期']" data-testid="reissue-signed" placeholder="如 2026-10-30" />
        </label>
        <label class="create-field">
          <span>备注说明</span>
          <input v-model="reissueValues['备注说明']" data-testid="reissue-note" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showReissue = false">取消</button>
          <button class="btn primary" data-testid="submit-reissue" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '签发续派' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="handling" class="modal-backdrop" data-testid="handle-modal">
      <form class="modal" @submit.prevent="submitHandling">
        <h3>{{ handling?.mode === 'return' ? '交回原件' : '报告实际送达' }}</h3>
        <p class="muted">
          {{ handling?.row['任务编号'] }} · {{ handling?.row['执行人'] }} · {{ handling?.row['令号'] }}
        </p>
        <label v-if="handling?.mode === 'return'" class="create-field">
          <span>原件回收人</span>
          <input v-model="handlingValues['原件回收人']" data-testid="handle-receiver" required />
        </label>
        <label v-else class="create-field">
          <span>签收日期</span>
          <input v-model="handlingValues['签收日期']" data-testid="handle-signed" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="handling = null">取消</button>
          <button class="btn primary" data-testid="submit-handling" type="submit">确认</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>待送 {{ pending.length }} 条，历史追溯 {{ traceRows.length }} 条</span>
      <span v-if="message" :class="messageIsError ? 'error-text' : 'ok-text'" data-testid="message">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  listOldPaper,
  listPendingDeliveries,
  reissueDelivery,
  runAction,
  traceDeliveries,
} from '@/api/backend-service'
import type { DeliveryRow } from '@/data/types'

const pending = ref<DeliveryRow[]>([])
const oldPaper = ref<DeliveryRow[]>([])
const traceRows = ref<DeliveryRow[]>([])
const village = ref('')
const banNo = ref('')
const version = ref('')
const executorFilter = ref('')
const traceBan = ref('')
const traceExecutor = ref('')
const traceDate = ref('')
const message = ref('')
const messageIsError = ref(false)
const showReissue = ref(false)
const submitting = ref(false)
const reissueValues = ref<Record<string, string>>({})
const handling = ref<{ mode: 'return' | 'report'; row: DeliveryRow } | null>(null)
const handlingValues = ref<Record<string, string>>({})

const pendingActions = ['领取纸件', '签收送达', '交回原件', '报告实际送达']
const transitCount = computed(() =>
  pending.value.filter((row) => row.status === '在途').length,
)
const doneCount = computed(() =>
  traceRows.value.filter((row) => row['有效送达']).length,
)

function notify(text: string, failed = false) {
  message.value = text
  messageIsError.value = failed
}

function currentFilters(): Record<string, string> {
  return {
    村组: village.value.trim(),
    令号: banNo.value.trim(),
    版本: version.value.trim(),
    执行人: executorFilter.value.trim(),
  }
}

async function loadPending() {
  try {
    const payload = await listPendingDeliveries(currentFilters())
    pending.value = payload.items
  } catch (error) {
    notify(error instanceof Error ? error.message : '待送任务读取失败', true)
  }
}

async function loadOldPaper() {
  try {
    oldPaper.value = (await listOldPaper()).items
  } catch (error) {
    notify(error instanceof Error ? error.message : '旧纸件清单读取失败', true)
  }
}

async function loadTrace() {
  try {
    const payload = await traceDeliveries({
      令号: traceBan.value.trim(),
      执行人: traceExecutor.value.trim(),
      签收日期: traceDate.value.trim(),
    })
    traceRows.value = payload.items
  } catch (error) {
    notify(error instanceof Error ? error.message : '送达结果追溯失败', true)
  }
}

async function refreshAll() {
  await Promise.all([loadPending(), loadOldPaper()])
}

function resetFilters() {
  village.value = ''
  banNo.value = ''
  version.value = ''
  executorFilter.value = ''
  void loadPending()
}

function openReissue() {
  reissueValues.value = {
    村组: village.value.trim(),
    执行人: '',
    令号: '',
    版本: version.value.trim(),
    旧件处理: '',
    原件回收人: '',
    签收日期: '',
    备注说明: '',
  }
  showReissue.value = true
}

async function submitReissue() {
  submitting.value = true
  try {
    const result = await reissueDelivery(reissueValues.value)
    if (!result.ok) throw new Error(result.message)
    notify(result.message)
    showReissue.value = false
    await refreshAll()
  } catch (error) {
    notify(error instanceof Error ? error.message : '续派失败', true)
  } finally {
    submitting.value = false
  }
}

function askReturn(row: DeliveryRow) {
  handling.value = { mode: 'return', row }
  handlingValues.value = { 原件回收人: '' }
}

function askReport(row: DeliveryRow) {
  handling.value = { mode: 'report', row }
  handlingValues.value = { 签收日期: '' }
}

async function submitHandling() {
  if (!handling.value) return
  try {
    const action = handling.value.mode === 'return' ? '交回原件' : '报告实际送达'
    const result = await runAction(
      'propaganda_delivery', Number(handling.value.row.id), action, handlingValues.value,
    )
    if (!result.ok) throw new Error(result.message)
    notify(result.message)
    handling.value = null
    await refreshAll()
  } catch (error) {
    notify(error instanceof Error ? error.message : '操作失败', true)
  }
}

async function applyDeliveryAction(action: string, row: DeliveryRow) {
  try {
    let values: Record<string, string> = {}
    if (action === '签收送达') {
      const signed = window.prompt('请输入签收日期（如 2026-11-21）', '')
      if (!signed) return
      values = { 签收日期: signed }
    }
    if (action === '交回原件' || action === '报告实际送达') {
      if (action === '交回原件') askReturn(row)
      else askReport(row)
      return
    }
    const result = await runAction('propaganda_delivery', Number(row.id), action, values)
    if (!result.ok) throw new Error(result.message)
    notify(result.message)
    await refreshAll()
  } catch (error) {
    notify(error instanceof Error ? error.message : '操作失败', true)
  }
}

onMounted(() => {
  void refreshAll()
})
</script>

<style scoped>
.section-title { font-size: 14px; margin: 18px 0 8px; }
.badge { display: inline-block; border-radius: 4px; padding: 1px 6px; font-size: 12px; }
.badge.ok { background: #e7f6ec; color: #18794e; }
.badge.warn { background: #fff7e6; color: #ad6800; }
.muted { color: var(--muted); font-size: 12px; }
.ok-text { color: #18794e; }
</style>
