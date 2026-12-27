import type { Theme } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import Anim from './components/Anim.vue'
import CallbackLab from './components/CallbackLab.vue'
import DownloadThreads from './components/DownloadThreads.vue'

/**
 * aex 文档站点的主题：在默认主题上注册教学组件。
 * 文章里写 <Anim id="..." /> 或 <CallbackLab />，组件必须用 PascalCase 标签。
 */
export default {
  extends: DefaultTheme,
  enhanceApp({ app }) {
    app.component('Anim', Anim)
    app.component('CallbackLab', CallbackLab)
    app.component('DownloadThreads', DownloadThreads)
  },
} satisfies Theme
