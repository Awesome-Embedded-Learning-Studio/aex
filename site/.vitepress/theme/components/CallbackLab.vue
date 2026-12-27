<script setup lang="ts">
import { computed, ref } from 'vue'

// 回调实验台：01-callback 的两条路线，一次只走一步。
// 「窗口先关」：点下载照片 → 关窗 → 照片下载完成。
// 「切到视频」：点下载照片 → 切到视频 → 照片下载完成。
// 按钮上的字就是下一步要做的事，读者不用自己排顺序。

type Tab = 'closed' | 'stale'

const STEPS: Record<Tab, string[]> = {
  closed: ['点下载照片', '关窗', '照片下载完成'],
  stale: ['点下载照片', '切到视频', '照片下载完成'],
}

const ROUTE_NOTES: Record<Tab, string> = {
  closed: '用户没等下完就关了窗。回调执行时，窗口已经销毁。',
  stale: '窗口一直开着。用户切到视频，照片的回调这才来。',
}

const tab = ref<Tab>('closed')
const step = ref(0) // 0 还没开始，1 回调存下，2 关窗或切到视频，3 回调执行
const asan = ref(false)
const log = ref<string[]>([])
const tip = ref('选一条路线，按「下一步」走。')

// 节选，行号对应正文里第一段 main.cpp：第 7 行是 set_progress 里的赋值，第 24 行是 lambda，
// 第 19 行是被改的 window。
const ASAN_REPORT = [
  '==ERROR: AddressSanitizer: stack-use-after-scope',
  '    #0 in Window::set_progress(int)   main.cpp:7',
  '    #1 in operator()                  main.cpp:24',
  "    'window' (line 19) <== Memory access is inside this variable",
]

const isClosed = computed(() => tab.value === 'closed')
const alive = computed(() => !(isClosed.value && step.value >= 2))
const file = computed(() => (!isClosed.value && step.value >= 2 ? 'video' : 'photo'))
const progress = computed(() => {
  if (step.value < 2) return 0
  if (isClosed.value) return 0
  return step.value >= 3 ? 100 : 20
})
const armed = computed(() => step.value >= 1)
const finished = computed(() => step.value >= 3)

const nextLabel = computed(() =>
  finished.value ? '重来' : `下一步：${STEPS[tab.value][step.value]}`,
)
const stepText = computed(() =>
  finished.value ? '3 步走完' : `第 ${step.value + 1} 步，共 3 步`,
)
const routeNote = computed(() => ROUTE_NOTES[tab.value])

function say(line: string) {
  log.value.push(line)
}

function reset() {
  step.value = 0
  log.value = []
  tip.value = '选一条路线，按「下一步」走。'
}

function pick(next: Tab) {
  if (next === tab.value) return
  tab.value = next
  reset()
}

function next() {
  if (step.value >= 3) {
    reset()
    return
  }

  step.value += 1

  if (step.value === 1) {
    tip.value = '回调存下来了。它记着 &window，等照片下完才执行。'
    return
  }

  if (step.value === 2) {
    if (isClosed.value) {
      say('window closed')
      tip.value = '窗口销毁了，打印一行 window closed。回调还在外面等着。'
    } else {
      say('video: 20%')
      tip.value = '用户切到了视频。窗口现在显示的是 video 的进度。'
    }
    return
  }

  if (isClosed.value) {
    if (asan.value) {
      log.value.push(...ASAN_REPORT)
      tip.value = 'AddressSanitizer 拦下了：写的是一个已经销毁的变量。按「重来」重新走。'
    } else {
      say('progress: 100%')
      tip.value = '程序没报错。窗口已经销毁，可这一次只是碰巧没出事。'
    }
  } else {
    say('video: 100%')
    tip.value = '视频才下到 20%，进度条却成了 100%。改错对象的是照片的回调。'
  }
}

// 走完一遍以后再动 AddressSanitizer 的开关，这一遍从头来，免得输出对不上开关。
function onAsanChange() {
  if (step.value >= 3) reset()
}
</script>

<template>
  <div class="cl" role="region" aria-label="回调实验台">
    <p class="cl-title">回调实验台</p>
    <p class="cl-sub">两条路线选一条，一次只走一步。按钮上的字，就是下一步要做的事。</p>

    <div class="cl-tabs" role="tablist" aria-label="两条路线">
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'closed'"
        :class="{ active: tab === 'closed' }"
        @click="pick('closed')"
      >
        窗口先关
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'stale'"
        :class="{ active: tab === 'stale' }"
        @click="pick('stale')"
      >
        切到视频
      </button>
    </div>
    <p class="cl-route">{{ routeNote }}</p>

    <div class="cl-stage">
      <div class="cl-card" :class="{ dead: !alive, fault: finished && isClosed && asan }">
        <div class="cl-card-label">窗口对象 <code>window</code></div>
        <div v-if="alive">
          <div class="cl-row"><span>file</span><span>"{{ file }}"</span></div>
          <div class="cl-row"><span>progress</span><span>{{ progress }}</span></div>
          <div
            class="cl-bar"
            role="progressbar"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="progress"
          >
            <span class="cl-bar-fill" :style="{ width: progress + '%' }"></span>
          </div>
          <div class="cl-state ok">窗口还开着</div>
        </div>
        <div v-else class="cl-ghost">
          <div class="cl-gone">window closed</div>
          <div class="cl-state dead">窗口已销毁</div>
        </div>
      </div>

      <div class="cl-wire" :class="{ broken: !alive, on: armed }" aria-hidden="true">
        <span class="cl-wire-label">&amp;window</span>
        <span class="cl-wire-arrow">
          <svg class="cl-wire-line" width="64" height="16" viewBox="0 0 64 16">
            <path class="cl-wire-dash" d="M62 8 H12" />
            <path class="cl-wire-head" d="M18 3 L12 8 L18 13" />
          </svg>
          <span class="cl-wire-x">✕</span>
        </span>
      </div>

      <div class="cl-card" :class="{ dim: !armed }">
        <div class="cl-card-label">照片的回调</div>
        <pre v-if="armed" class="cl-code">[&amp;window] {
  window.set_progress(100);
  window.show();
}</pre>
        <div v-else class="cl-gone">还没存下来</div>
      </div>
    </div>

    <div class="cl-controls">
      <span class="cl-step">{{ stepText }}</span>
      <button type="button" class="cl-next" @click="next">{{ nextLabel }}</button>
    </div>

    <label class="cl-asan">
      <input v-model="asan" type="checkbox" @change="onAsanChange" />
      <span>开启 AddressSanitizer（<code>-fsanitize=address</code>）</span>
    </label>

    <p class="cl-tip">{{ tip }}</p>

    <div class="cl-console" aria-live="polite">
      <div class="cl-console-label">输出</div>
      <pre v-if="log.length">{{ log.join('\n') }}</pre>
      <div v-else class="cl-empty">（还没有输出）</div>
    </div>
  </div>
</template>

<style scoped>
.cl {
  margin: 24px 0;
  padding: 16px 20px 18px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 12px;
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
}

.cl-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
}

.cl-sub {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--vp-c-text-2);
}

.cl-tabs {
  display: flex;
  gap: 8px;
  margin-top: 14px;
}

.cl-tabs button {
  padding: 6px 14px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  background: var(--vp-c-bg);
  color: var(--vp-c-text-2);
  font-size: 14px;
  cursor: pointer;
}

.cl-tabs button.active {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
  font-weight: 600;
}

.cl-route {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--vp-c-text-2);
}

.cl-stage {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px minmax(0, 1fr);
  align-items: stretch;
  gap: 8px;
  margin: 14px 0 12px;
}

.cl-card {
  flex: 1;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 10px;
  background: var(--vp-c-bg);
  transition: opacity 0.2s;
}

.cl-card.dim {
  opacity: 0.55;
}

.cl-card.dead {
  border-style: dashed;
  opacity: 0.7;
}

.cl-card.fault {
  animation: cl-fault 0.5s ease;
}

@keyframes cl-fault {
  0% { box-shadow: 0 0 0 0 rgba(229, 72, 77, 0.55); }
  100% { box-shadow: 0 0 0 8px rgba(229, 72, 77, 0); }
}

.cl-ghost {
  animation: cl-ghost-in 0.4s ease-out both;
}

@keyframes cl-ghost-in {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: translateY(0); }
}

.cl-wire {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  color: var(--vp-c-brand-1);
  transition: color 0.25s;
}

.cl-wire:not(.on) {
  visibility: hidden;
}

.cl-wire-label {
  font-family: var(--vp-font-family-mono);
  font-size: 11px;
  line-height: 1.2;
}

.cl-wire-arrow {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.cl-wire-line {
  overflow: visible;
}

.cl-wire-dash,
.cl-wire-head {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.cl-wire-dash {
  stroke-dasharray: 4 4;
  animation: cl-flow 1.1s linear infinite;
}

@keyframes cl-flow {
  to { stroke-dashoffset: -16; }
}

.cl-wire-x {
  display: none;
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  padding: 0 3px;
  background: var(--vp-c-bg-soft);
  font-size: 13px;
  font-weight: 700;
  line-height: 1.2;
}

.cl-wire.broken {
  color: #e5484d;
}

.cl-wire.broken .cl-wire-dash {
  stroke-dasharray: 2 6;
  animation: none;
}

.cl-wire.broken .cl-wire-x {
  display: block;
  animation: cl-pop 0.3s ease-out both;
}

@keyframes cl-pop {
  from { transform: translate(-50%, -50%) scale(0.4); opacity: 0; }
  to { transform: translate(-50%, -50%) scale(1); opacity: 1; }
}

.cl-card-label {
  margin-bottom: 6px;
  font-size: 12px;
  color: var(--vp-c-text-2);
}

.cl-row {
  display: flex;
  justify-content: space-between;
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
  line-height: 1.7;
}

.cl-bar {
  height: 10px;
  margin-top: 6px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 5px;
  background: var(--vp-c-bg-alt);
  overflow: hidden;
}

.cl-bar-fill {
  display: block;
  height: 100%;
  background: var(--vp-c-brand-1);
  transition: width 0.45s ease;
}

.cl-code {
  margin: 0;
  padding: 0;
  background: transparent;
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
}

.cl-gone {
  font-family: var(--vp-font-family-mono);
  font-size: 13px;
  color: var(--vp-c-text-2);
}

.cl-state {
  margin-top: 6px;
  font-size: 12px;
}

.cl-state.ok {
  color: var(--vp-c-brand-1);
}

.cl-state.dead {
  color: #e5484d;
}

.cl-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.cl-step {
  font-size: 13px;
  color: var(--vp-c-text-2);
}

.cl-next {
  padding: 6px 16px;
  border: 1px solid var(--vp-c-brand-1);
  border-radius: 8px;
  background: var(--vp-c-bg);
  color: var(--vp-c-brand-1);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.cl-next:hover {
  background: var(--vp-c-brand-soft);
}

.cl-asan {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  font-size: 13px;
  color: var(--vp-c-text-2);
  cursor: pointer;
}

.cl-asan input {
  accent-color: var(--vp-c-brand-1);
}

.cl-asan code {
  white-space: nowrap;
}

.cl-tip {
  min-height: 1.5em;
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--vp-c-text-1);
}

.cl-console {
  margin-top: 10px;
  padding: 8px 12px 10px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 8px;
  background: var(--vp-c-bg-alt);
}

.cl-console-label {
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--vp-c-text-2);
}

.cl-console pre {
  margin: 0;
  overflow-x: auto;
  font-size: 12.5px;
  line-height: 1.6;
}

.cl-empty {
  font-size: 12.5px;
  color: var(--vp-c-text-3);
}

@media (max-width: 640px) {
  .cl-stage {
    grid-template-columns: 1fr;
  }
  .cl-wire {
    display: none;
  }
}
</style>
