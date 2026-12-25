import { createApp } from 'vue'
import App from '@/App.vue'
import '@/styles/index.css'
import '@/styles/studio.css'
import { initBridge } from '@/bridge'
import { ensureYearFonts } from '@/engine/fonts'
import { initializeEditor } from '@/stores/editor'

async function start() {
  const [bridgeResult] = await Promise.all([initBridge(), ensureYearFonts()])
  initializeEditor(bridgeResult.bootstrap, bridgeResult.mode)
  createApp(App).mount('#app')
}

start().catch((error) => {
  console.error('Yearly Photo 启动失败', error)
  const root = document.querySelector('#app')
  if (root) {
    root.innerHTML = `
      <main style="font-family:'Microsoft YaHei UI',sans-serif;min-height:100vh;display:grid;place-items:center;background:#f3f4f6;color:#20242a;padding:32px">
        <section style="max-width:520px;background:#fff;border:1px solid #e2e5e9;border-radius:8px;padding:28px">
          <h1 style="font-size:20px;margin:0 0 10px">Yearly Photo 无法启动</h1>
          <p style="line-height:1.7;color:#66707c;margin:0 0 12px">请刷新页面重试；如果正在桌面端打开，请确认本地资源服务已经启动。</p>
          <pre style="white-space:pre-wrap;background:#f4f5f7;padding:12px;border-radius:6px;font-size:12px">${String((error as Error)?.message || error)}</pre>
        </section>
      </main>`
  }
})
