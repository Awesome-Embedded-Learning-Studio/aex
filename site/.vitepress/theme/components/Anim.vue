<script setup lang="ts">
// 教学动画嵌入组件：markdown 里 <Anim id="weakptr-01-window-closed" /> 一行接入。
// id = animations/generated/data/**/<id>.json 的文件名（= animy_maker DSL 文件名）。
// 播放器与数据由 animy_maker 编译产出（-o 直达 generated/），勿手改；
// 新增动画只需重新编译，本文件零改动。做法与 Tutorial_AwesomeModernCPP 相同。
// 注：generated/README.md 是编译器随产物写的通用模板，其中「接入 VitePress」
// 一节不适用于本仓——本仓统一走本包装组件 <Anim id>，数据自动收集，页面零 import。
import { computed } from 'vue'
import AnimPlayer from './animations/generated/AnimPlayer.vue'

const modules = import.meta.glob('./animations/generated/data/**/*.json', { eager: true })
const registry: Record<string, any> = {}
for (const [p, m] of Object.entries(modules)) {
  const id = p.match(/([\w-]+)\.json$/)![1]
  if (registry[id] && import.meta.env.DEV) {
    console.warn(`[Anim] 动画 id 重复: ${id} (${p}) —— 文件名必须全局唯一`)
  }
  registry[id] = (m as any).default
}

const props = defineProps<{ id: string }>()
const data = computed(() => registry[props.id])
</script>

<template>
  <AnimPlayer v-if="data" :key="id" :data="data" />
  <p v-else>动画 <code>{{ id }}</code> 未找到</p>
</template>
