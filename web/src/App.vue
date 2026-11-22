<template>
  <div>
    <header v-if="authed" class="top">
      <div class="brand-block">
        <p class="eyebrow">OralEval Hub</p>
        <h1>智能口语评测中台</h1>
        <p class="sub">Java 业务履约 · Kafka 异步 · Python 多 Agent 评分</p>
      </div>
      <nav class="nav">
        <router-link to="/">首页</router-link>
        <router-link to="/evaluate">发起测评</router-link>
        <button class="secondary nav-exit" @click="logout">退出</button>
      </nav>
    </header>
    <router-view />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const authed = computed(() => !!localStorage.getItem('token'))

function logout() {
  localStorage.removeItem('token')
  localStorage.removeItem('displayName')
  router.push('/login')
}
</script>

<style scoped>
.top {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin-bottom: 22px;
  animation: rise 0.5s ease both;
}

.top.compact { margin-bottom: 8px; }

.eyebrow {
  margin: 0 0 4px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--accent);
}

.brand-block h1 { max-width: 14ch; }

.nav {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.nav a {
  color: var(--ink);
  text-decoration: none;
  font-weight: 600;
  padding: 8px 12px;
  border-radius: 10px;
  transition: background 0.15s;
}

.nav a.router-link-active {
  background: rgba(26, 107, 82, 0.12);
  color: var(--accent);
}

.nav-exit {
  padding: 8px 12px;
  box-shadow: none;
}

@keyframes rise {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: none; }
}

@media (max-width: 640px) {
  .top { flex-direction: column; }
}
</style>
