<template>
  <div class="hero-login">
    <div class="card hero-panel">
      <h2 class="brand-mark">OralEval Hub</h2>
      <p class="brand-tag">
        智能口语评测中台：买次数、异步履约、多 Agent 出报告。登录后即可完整体验。
      </p>

      <div class="field" style="margin-bottom:12px">
        <label>用户名</label>
        <input v-model="username" placeholder="demo" autocomplete="username" />
      </div>
      <div class="field" style="margin-bottom:16px">
        <label>密码</label>
        <input v-model="password" type="password" placeholder="demo123" autocomplete="current-password" />
      </div>

      <div class="row">
        <button @click="doLogin" :disabled="loading">登录</button>
        <button class="secondary" @click="doRegister" :disabled="loading">注册</button>
      </div>

      <p class="muted" style="margin-top:14px">演示账号：demo / demo123</p>
      <div class="err" v-if="error">{{ error }}</div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { login, register } from '../api'

const router = useRouter()
const username = ref('demo')
const password = ref('demo123')
const loading = ref(false)
const error = ref('')

async function doLogin() {
  error.value = ''
  loading.value = true
  try {
    const { data } = await login(username.value, password.value)
    localStorage.setItem('token', data.token)
    localStorage.setItem('displayName', data.displayName)
    router.push('/')
  } catch (e) {
    error.value = e.message || '登录失败'
  } finally {
    loading.value = false
  }
}

async function doRegister() {
  error.value = ''
  loading.value = true
  try {
    const { data } = await register(username.value, password.value, username.value)
    localStorage.setItem('token', data.token)
    localStorage.setItem('displayName', data.displayName)
    router.push('/')
  } catch (e) {
    error.value = e.message || '注册失败'
  } finally {
    loading.value = false
  }
}
</script>
