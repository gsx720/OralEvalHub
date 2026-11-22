<template>
  <div>
    <section class="card">
      <div class="section-head">
        <h3>发起测评</h3>
        <span class="muted">扣 1 次 · 异步评分</span>
      </div>
      <p class="flow muted">
        流程：Java 扣额度 → Outbox/Kafka → Python Agent（Analyzer → Grader → Critic）→ 回写报告
      </p>

      <div class="field" style="margin-bottom:12px">
        <label>主题</label>
        <input v-model="topicTitle" placeholder="例如：校园生活" />
      </div>
      <div class="field" style="margin-bottom:12px">
        <label>Part1 转写</label>
        <textarea v-model="part1" />
      </div>
      <div class="field" style="margin-bottom:12px">
        <label>Part2 转写</label>
        <textarea v-model="part2" />
      </div>
      <div class="field" style="margin-bottom:14px">
        <label>Part3 转写</label>
        <textarea v-model="part3" />
      </div>

      <button @click="runEval" :disabled="loading || !part1.trim()">
        {{ loading ? '评分进行中…' : '提交评分（扣 1 次）' }}
      </button>
      <div class="err" v-if="error">{{ error }}</div>
      <div class="ok" v-if="statusTip">{{ statusTip }}</div>
    </section>

    <section class="card" v-if="report">
      <div class="section-head">
        <h3>评分报告</h3>
        <span class="badge" :class="statusClass(report.status)">
          <span class="status-dot"></span>{{ report.status }}
        </span>
      </div>

      <div class="total-line">
        <span class="total-label">总分</span>
        <span class="total-score">{{ report.overallScore ?? parsed?.overall_score ?? '-' }}</span>
        <span class="muted">/ 30 · {{ report.sessionNo }}</span>
      </div>

      <div class="score-grid" v-if="dims.length">
        <div class="score-tile" v-for="d in dims" :key="d.key">
          <div class="dim">{{ d.key }} · {{ d.label }}</div>
          <div class="val">{{ d.score }}</div>
          <p class="muted" style="margin:8px 0 0; line-height:1.4">{{ d.comment }}</p>
        </div>
      </div>

      <p class="muted" v-if="parsed?.overall_comment" style="line-height:1.55; margin:8px 0 14px">
        {{ parsed.overall_comment }}
      </p>

      <details v-if="report.lastError">
        <summary class="muted">最近错误</summary>
        <p class="err">{{ report.lastError }}</p>
      </details>

      <details>
        <summary class="muted">原始 JSON</summary>
        <pre style="margin-top:10px">{{ prettyReport }}</pre>
      </details>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { createSession, getSession, submitEvaluate } from '../api'

const topicTitle = ref('校园生活')
const part1 = ref('这张图片里有很多学生在图书馆学习，我觉得学习氛围很好。')
const part2 = ref('我认为坚持阅读可以帮助我们更好地了解世界。')
const part3 = ref('未来我想继续提高中文表达能力，多和朋友交流。')
const loading = ref(false)
const error = ref('')
const statusTip = ref('')
const report = ref(null)

const LABEL = { A: '语言', B1: '描述', B2: '问答', C: '互动' }

const parsed = computed(() => {
  if (!report.value?.reportJson) return null
  try { return JSON.parse(report.value.reportJson) }
  catch { return null }
})

const dims = computed(() => {
  const p = parsed.value
  if (!p) return []
  return ['A', 'B1', 'B2', 'C']
    .filter((k) => p[k])
    .map((k) => ({
      key: k,
      label: LABEL[k] || k,
      score: p[k]?.score ?? '-',
      comment: p[k]?.comment || ''
    }))
})

const prettyReport = computed(() => {
  if (!report.value?.reportJson) return '等待 Agent 回写中…'
  try { return JSON.stringify(JSON.parse(report.value.reportJson), null, 2) }
  catch { return report.value.reportJson }
})

function statusClass(status) {
  if (status === 'FINISHED') return ''
  if (status === 'FAILED') return 'danger'
  if (status === 'QUEUED' || status === 'EVALUATING') return 'warn'
  return 'neutral'
}

async function waitFinished(id) {
  for (let i = 0; i < 40; i++) {
    const { data } = await getSession(id)
    report.value = data
    statusTip.value = `当前状态：${data.status}${data.lastError ? ' · ' + data.lastError : ''}`
    if (data.status === 'FINISHED' || data.status === 'FAILED') return data
    await new Promise((r) => setTimeout(r, 1500))
  }
  throw new Error('评分超时，请稍后在首页会话列表查看')
}

async function runEval() {
  error.value = ''
  statusTip.value = ''
  loading.value = true
  try {
    const created = await createSession(topicTitle.value)
    const queued = await submitEvaluate(created.data.id, part1.value, part2.value, part3.value)
    report.value = queued.data
    statusTip.value = `已入队：${queued.data.status}，等待 Agent…`
    await waitFinished(queued.data.id)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.flow { margin: 0 0 16px; line-height: 1.5; }

.total-line {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 8px;
}

.total-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}

.total-score {
  font-family: var(--font-display);
  font-size: 2.4rem;
  color: var(--accent);
  line-height: 1;
}

details { margin-top: 12px; }
summary { cursor: pointer; font-weight: 600; }
</style>
