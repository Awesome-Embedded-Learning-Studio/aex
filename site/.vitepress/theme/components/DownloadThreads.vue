<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

const props = defineProps<{ scene?: 'switch' }>()
const panel = ref<HTMLElement>()
const tick = ref(0)
const photo = computed(() => Math.min(100, 40 + tick.value))
const video = computed(() => Math.min(20, Math.floor(tick.value / 2)))
const switched = computed(() => tick.value >= 40)
const shown = computed(() => switched.value ? video.value : photo.value)
const files = ['照片.jpg', '视频.mp4', '课件.pdf', '源码.zip', '笔记.md', '录音.wav']
const playing = ref(false)
const finished = ref(false)
const run = ref(0)

let observer: IntersectionObserver | undefined
onMounted(() => {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  if (props.scene !== 'switch') {
    playing.value = true
    return
  }
  observer = new IntersectionObserver(([entry]) => {
    if (entry.intersectionRatio < 0.6) return
    observer?.disconnect()
    playing.value = true
  }, { threshold: 0.6 })
  observer.observe(panel.value!)
})
onUnmounted(() => observer?.disconnect())

watch(playing, (active, _, cleanup) => {
  if (!active || props.scene !== 'switch') return
  const timer = window.setInterval(() => {
    tick.value++
    if (tick.value === 70) finish()
  }, 150)
  cleanup(() => window.clearInterval(timer))
})

function toggle() {
  observer?.disconnect()
  if (finished.value) {
    tick.value = 0
    run.value++
    finished.value = false
  }
  playing.value = !playing.value
}

function finish() {
  playing.value = false
  finished.value = true
}
</script>

<template>
  <div ref="panel" class="threads" :class="{ playing }">
    <div class="toolbar">
      <strong>{{ scene === 'switch' ? '这根进度条现在显示谁的进度？' : '下载照片时，列表还能滚动吗？' }}</strong>
      <button type="button" @click="toggle">
        {{ finished ? '重播' : playing ? '暂停' : '播放' }}
      </button>
    </div>
    <div v-if="scene === 'switch'" class="lanes switching">
      <div class="lane">
        <strong>下载线程</strong>
        <div v-for="(progress, index) in [photo, video]" :key="index">
          <div class="value">{{ files[index] }} <b>{{ progress }}%</b></div>
          <div class="track"><div class="fill" :style="{ width: `${progress}%` }" /></div>
        </div>
        <span>{{ photo === 100 ? '照片已保存，通知 UI 线程' : '正在写入文件' }}</span>
      </div>
      <div class="lane ui">
        <strong>UI 线程 · 同一个进度窗口</strong>
        <div class="selection">
          <span :class="{ selected: !switched }">照片.jpg</span>
          <span :class="{ selected: switched }">视频.mp4</span>
        </div>
        <div>
          <div class="value">{{ switched ? '视频.mp4' : '照片.jpg' }} <b>{{ shown }}%</b></div>
          <div class="track"><div class="fill" :style="{ width: `${shown}%` }" /></div>
        </div>
        <span role="status" :class="{ received: finished }">{{ finished ? '已收到通知：照片下载完成' : switched ? '您点了视频，正在查看视频进度' : '您正在查看照片的进度' }}</span>
      </div>
    </div>
    <div v-else :key="run" class="lanes">
      <div class="lane">
        <strong>下载线程</strong>
        <div class="transfer">
          <span>服务器</span>
          <div class="wire" aria-hidden="true"><i>1010</i></div>
          <span>写入照片.jpg</span>
        </div>
        <div class="track"><div class="bytes" @animationend="finish" /></div>
        <span role="status">{{ finished ? '照片已保存' : '接收数据，写入文件' }}</span>
      </div>
      <div class="lane ui">
        <strong>UI 线程</strong>
        <div class="list">
          <div class="rows">
            <div v-for="file in files" :key="file" class="file">{{ file }}</div>
          </div>
          <div class="thumb" />
        </div>
        <span>响应滚轮，滚动下载列表</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.threads {
  --duration: 12s;
  --motion: paused;
  margin: 20px 0;
  padding: 14px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 14px;
  font-size: 14px;
  line-height: 1.6;
}
.playing { --motion: running; }
.toolbar, .transfer { display: flex; align-items: center; gap: 10px; }
.toolbar { justify-content: space-between; margin-bottom: 12px; }
button {
  flex: none;
  padding: 4px 14px;
  border-radius: 16px;
  color: var(--vp-button-brand-text);
  background: var(--vp-button-brand-bg);
}
button:hover { background: var(--vp-button-brand-hover-bg); }
.lanes { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 235px), 1fr)); gap: 12px; }
.lane {
  --accent: var(--vp-c-brand-1);
  display: grid;
  grid-template-rows: auto 1fr auto auto;
  gap: 10px;
  padding: 14px;
  background: var(--vp-c-bg-soft);
  border-radius: 10px;
}
.lane strong { color: var(--accent); }
.lane > span { font-size: 13px; color: var(--vp-c-text-2); }
.transfer { min-height: 54px; font-size: 13px; }
.wire { flex: 1; background: var(--vp-c-divider); height: 2px; position: relative; }
.wire i {
  position: absolute;
  top: -10px;
  padding: 0 4px;
  border-radius: 4px;
  background: var(--accent);
  color: var(--vp-c-bg);
  font: 11px/20px var(--vp-font-family-mono);
  animation: packet 1.5s linear 8 both;
}
.track { height: 8px; border-radius: 4px; background: var(--vp-c-divider); overflow: hidden; }
.bytes { height: 100%; background: var(--accent); transform-origin: left; animation: save var(--duration) linear both; }
.ui { --accent: var(--vp-c-green-1); grid-template-rows: auto 1fr auto; }
.switching .lane { grid-template-rows: auto 1fr auto auto; }
.value, .selection { display: flex; justify-content: space-between; gap: 4px; margin-bottom: 5px; }
.value b { font-variant-numeric: tabular-nums; }
.selection { padding: 3px; border-radius: 6px; background: var(--vp-c-bg); font-size: 13px; }
.selection span { flex: 1; text-align: center; border-radius: 4px; }
.selected { background: var(--vp-c-green-soft); color: var(--accent); font-weight: bold; }
.fill { height: 100%; background: var(--accent); }
.lane .received { color: var(--accent); font-weight: bold; }
.list { position: relative; overflow: hidden; height: 90px; background: var(--vp-c-bg); border-radius: 6px; }
.file { padding-left: 12px; line-height: 30px; font-size: 13px; border-left: 3px solid var(--accent); }
.thumb { position: absolute; right: 5px; top: 0; width: 4px; height: 50%; background: var(--accent); border-radius: 2px; }
.rows { --end: -50%; }
.thumb { --end: 100%; }
.rows, .thumb { animation: scroll-list var(--duration) ease-in-out both; }
.threads :is(.wire i, .bytes, .rows, .thumb) { animation-play-state: var(--motion); }
@keyframes packet {
  from { left: 0; }
  85%, to { left: 100%; transform: translateX(-100%); }
  to { opacity: 0; }
}
@keyframes save {
  from { transform: scaleX(0); }
  to { transform: scaleX(1); }
}
@keyframes scroll-list {
  0%, 10%, 50%, 60%, 100% { transform: translateY(0); }
  25%, 38%, 75%, 88% { transform: translateY(var(--end)); }
}
</style>
