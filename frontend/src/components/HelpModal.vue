<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import {
  Camera,
  Check,
  Crop,
  Keyboard,
  Lock,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-vue-next'
import { closeHelp, editor } from '@/stores/editor'

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape' && editor.helpOpen) closeHelp()
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Transition name="modal-fade">
    <div v-if="editor.helpOpen" class="modal-backdrop" role="presentation" @pointerdown.self="closeHelp">
      <section class="help-dialog" role="dialog" aria-modal="true" aria-labelledby="help-title">
        <header class="help-dialog__head">
          <div class="help-dialog__title">
            <span class="help-dialog__mark"><Camera :size="20" /></span>
            <div>
              <h2 id="help-title">使用帮助</h2>
              <p>Yearly Photo {{ editor.bridgeMode === 'pywebview' ? '桌面版' : '浏览器演示版' }} · 三步完成年度海报</p>
            </div>
          </div>
          <button type="button" class="dialog-close" title="关闭  Esc" aria-label="关闭帮助" @click="closeHelp">
            <X :size="18" />
          </button>
        </header>

        <div class="help-dialog__body">
          <div class="help-steps">
            <div class="help-step">
              <span class="help-step__number">1</span>
              <div>
                <strong>导入照片</strong>
                <p>拖入 JPG / PNG 或点顶栏“导入照片”。软件会分析色彩并自动铺满画布。</p>
              </div>
            </div>
            <div class="help-step">
              <span class="help-step__number">2</span>
              <div>
                <strong>挑选与微调</strong>
                <p>右侧按“构图、年份、成品”切换面板；在左侧胶片库交换图片、锁定或调整裁剪焦点。</p>
              </div>
            </div>
            <div class="help-step">
              <span class="help-step__number">3</span>
              <div>
                <strong>保存并导出</strong>
                <p>保存可继续编辑的 .yphoto 工程，再导出 2K～8K 的 JPG 或 PNG 成品。</p>
              </div>
            </div>
          </div>

          <div class="help-shortcuts">
            <h3><Keyboard :size="16" /> 常用快捷键</h3>
            <dl>
              <div><dt>切换编辑阶段</dt><dd><kbd>Alt</kbd> <kbd>1</kbd> 构图 / <kbd>2</kbd> 年份 / <kbd>3</kbd> 成品</dd></div>
              <div><dt>撤销 / 重做</dt><dd><kbd>Ctrl</kbd> <kbd>Z</kbd> / <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>Z</kbd></dd></div>
              <div><dt>保存工程</dt><dd><kbd>Ctrl</kbd> <kbd>S</kbd></dd></div>
              <div><dt>缩放画布</dt><dd><kbd>Ctrl</kbd> + 滚轮</dd></div>
              <div><dt>平移画布</dt><dd>空格拖动 / 鼠标中键 / 平移工具</dd></div>
              <div><dt>试用样式后回退</dt><dd><kbd>Esc</kbd>，确认按 <kbd>Enter</kbd></dd></div>
              <div><dt>裁剪焦点</dt><dd><kbd>Enter</kbd> 确认 · <kbd>Esc</kbd> 取消</dd></div>
              <div><dt>移动年份</dt><dd>开启移动工具或按住 <kbd>Alt</kbd> 拖动</dd></div>
              <div><dt>交换照片</dt><dd>拖动左侧缩略图到另一张照片上</dd></div>
            </dl>
          </div>

          <div class="help-notes">
            <div><Sparkles :size="16" /><span>年份样式单击即可在主画布试用，按 Enter 保留、Esc 回退。</span></div>
            <div><Crop :size="16" /><span>选中照片后滚轮缩放取景，拖动平移，单击照片即可指定保留焦点。</span></div>
            <div><Lock :size="16" /><span>锁定照片后，同一排版下重新排序会保留它的位置。</span></div>
            <div><ShieldCheck :size="16" /><span>所有照片只在本机处理。从工程移除照片不会删除源文件。</span></div>
          </div>
        </div>

        <footer class="help-dialog__foot">
          <span><Check :size="14" /> 修改会持续保留在撤销历史中</span>
          <button type="button" class="button button--neutral button--compact" @click="closeHelp">开始编辑</button>
        </footer>
      </section>
    </div>
  </Transition>
</template>
