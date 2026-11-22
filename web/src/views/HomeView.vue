<template>
  <div>
    <section class="card welcome">
      <div class="row" style="justify-content:space-between; align-items:flex-start">
        <div>
          <p class="muted" style="margin:0 0 4px">欢迎回来</p>
          <h3 style="margin:0">{{ displayName || '学员' }}</h3>
          <p class="muted" style="margin-top:8px">剩余测评额度可用于发起口语评分会话</p>
        </div>
        <div class="welcome-side">
          <span class="badge">剩余 {{ balance }} 次</span>
          <router-link class="btn" to="/evaluate">去测评</router-link>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="section-head">
        <h3>购买套餐</h3>
        <span class="muted">幂等下单 · 即时入账</span>
      </div>
      <div class="pkg-grid">
        <div class="pkg-tile" v-for="p in packages" :key="p.id">
          <div>
            <strong>{{ p.name }}</strong>
            <p class="muted" style="margin:6px 0 0">含 {{ p.quotaAmount }} 次测评</p>
          </div>
          <div class="price">¥{{ (p.priceCent / 100).toFixed(2) }}</div>
          <button @click="buy(p)" :disabled="loading">购买</button>
        </div>
      </div>
      <div class="ok" v-if="orderMsg">{{ orderMsg }}</div>
      <div class="err" v-if="error">{{ error }}</div>
    </section>

    <section class="card">
      <div class="section-head">
        <h3>我的订单</h3>
        <span class="muted">订单 JOIN 套餐</span>
      </div>
      <div v-if="!orders.length" class="muted">暂无订单，先选一套餐体验完整链路</div>
      <div class="list-item" v-for="o in orders" :key="o.id">
        <div style="flex:1">
          <strong>{{ o.packageName }}</strong>
          <div class="muted">{{ o.orderNo }} · +{{ o.quotaAmount }} 次 · ¥{{ (o.amountCent / 100).toFixed(2) }}</div>
        </div>
        <span class="badge">{{ o.status }}</span>
      </div>
    </section>

    <section class="card">
      <div class="section-head">
        <h3>我的会话</h3>
        <span class="muted">分片内列表</span>
      </div>
      <div v-if="!sessions.length" class="muted">还没有会话，去发起一次测评吧</div>
      <div class="list-item" v-for="s in sessions" :key="s.id">
        <div style="flex:1">
          <strong>#{{ s.id }} {{ s.topicTitle }}</strong>
          <div class="muted">
            总分 {{ s.overallScore ?? '-' }}
            <span v-if="s.displayName"> · {{ s.displayName }}</span>
          </div>
        </div>
        <span class="badge" :class="statusClass(s.status)">
          <span class="status-dot"></span>{{ s.status }}
        </span>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { createOrder, getDashboard, listPackages } from '../api'

const displayName = ref(localStorage.getItem('displayName') || '')
const balance = ref(0)
const packages = ref([])
const orders = ref([])
const sessions = ref([])
const loading = ref(false)
const error = ref('')
const orderMsg = ref('')

function statusClass(status) {
  if (status === 'FINISHED') return ''
  if (status === 'FAILED') return 'danger'
  if (status === 'QUEUED' || status === 'EVALUATING') return 'warn'
  return 'neutral'
}

async function refresh() {
  const [pkgRes, dashRes] = await Promise.all([listPackages(), getDashboard()])
  packages.value = pkgRes.data
  balance.value = dashRes.data.balance
  orders.value = dashRes.data.recentOrders || []
  sessions.value = dashRes.data.sessions || []
  if (dashRes.data.displayName) {
    displayName.value = dashRes.data.displayName
    localStorage.setItem('displayName', dashRes.data.displayName)
  }
}

async function buy(p) {
  orderMsg.value = ''
  error.value = ''
  loading.value = true
  try {
    const { data } = await createOrder(p.id, `web-${p.id}-${Date.now()}`)
    orderMsg.value = `下单成功 ${data.orderNo}，已到账 ${data.quotaAmount} 次`
    await refresh()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try { await refresh() } catch (e) { error.value = e.message }
})
</script>

<style scoped>
.welcome-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
}

.btn {
  display: inline-block;
  text-decoration: none;
  text-align: center;
}

@media (max-width: 640px) {
  .welcome-side { align-items: stretch; width: 100%; }
}
</style>
