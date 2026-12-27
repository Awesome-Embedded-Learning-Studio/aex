import { defineConfig } from 'vitepress'
import type { DefaultTheme } from 'vitepress'
import type MarkdownIt from 'markdown-it'
import { execSync } from 'node:child_process'
import { existsSync, readdirSync, statSync } from 'node:fs'
import { dirname, join, normalize, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { cppTemplateEscapePlugin } from './plugins/escape-cpp-templates'

/**
 * aex 的文档站点。
 * 内容只来自仓根的 documentation/，aex 库自己的文档不进这里。
 * 在 site/ 目录下运行：pnpm dev、pnpm build、pnpm preview。
 */

const SRC = fileURLToPath(new URL('../../documentation', import.meta.url))
const REPO_ROOT = resolve(SRC, '..')
const LEGACY = 'video/legacy'
const REPO_URL = 'https://github.com/Awesome-Embedded-Learning-Studio/aex'

// 站点部署在 GitHub Pages 的 /aex/ 子路径下。开发服务器也在同一路径下，做法与 Tutorial_AwesomeModernCPP 相同。
const SITE_BASE = '/aex/'

// 文档里指向代码的链接，在站点上换成 GitHub 地址。分支默认取当前检出的分支，部署时用 AEX_GIT_REF 指定。
const gitRef =
  process.env.AEX_GIT_REF ??
  execSync('git rev-parse --abbrev-ref HEAD', { cwd: REPO_ROOT }).toString().trim()

const toPosix = (p: string) => p.split(sep).join('/')
const strip = (f: string) => f.replace(/\.md$/, '')
const mdFiles = (rel: string) =>
  readdirSync(join(SRC, rel))
    .filter(f => f.endsWith('.md'))
    .sort((a, b) => (a === 'README.md' ? -1 : b === 'README.md' ? 1 : a.localeCompare(b)))

// documentation/ 下的文件对应的页面地址，例如 video/legacy/argparser.md -> /video/legacy/argparser
const page = (rel: string) => encodeURI(`/${strip(toPosix(rel))}`)

const overviewFiles = ['README.md', 'video_list.md', 'ROADMAP.md', 'TUTORIAL.md']
const overviewLabels: Record<string, string> = {
  'README.md': '旧版仓库说明',
  'video_list.md': '视频总表',
  'ROADMAP.md': '路线图',
  'TUTORIAL.md': 'DirScanner 教程',
}
const tutorialDirs = () =>
  readdirSync(join(SRC, LEGACY, 'tutorial'), { withFileTypes: true })
    .filter(d => d.isDirectory())
    .map(d => d.name)
    .sort()

const sidebar: DefaultTheme.SidebarMulti = {
  '/video/library/': [
    {
      text: '组件实践 · WeakPtr',
      items: [
        { text: '窗口关了，回调还会来吗？', link: '/video/library/00-weak-ptr/01-callback' },
        { text: '标准库的弱指针够用吗？', link: '/video/library/00-weak-ptr/02-ownership' },
        { text: '让旧回调失效', link: '/video/library/00-weak-ptr/03-state' },
        { text: '手写引用计数', link: '/video/library/00-weak-ptr/04-manual' },
        { text: '切换下载，登录状态怎么没了？', link: '/video/library/00-weak-ptr/05-integration' },
      ],
    },
  ],
  [`/${LEGACY}/`]: [
    {
      text: '总览',
      items: overviewFiles.map(f => ({ text: overviewLabels[f], link: page(`${LEGACY}/${f}`) })),
    },
    {
      text: '视频目录',
      items: mdFiles(LEGACY)
        .filter(f => !overviewFiles.includes(f))
        .map(f => ({ text: strip(f), link: page(`${LEGACY}/${f}`) })),
    },
    {
      text: '系列教程',
      collapsed: false,
      items: tutorialDirs().map(name => ({
        text: name,
        items: mdFiles(`${LEGACY}/tutorial/${name}`).map(f => ({
          text: f === 'README.md' ? '概览' : strip(f),
          link: page(`${LEGACY}/tutorial/${name}/${f}`),
        })),
      })),
    },
  ],
}

/**
 * 源文件里的链接保持仓库相对路径，这样在 GitHub 上直接读也是通的。渲染成站点页面时做两种换算：
 * 1. 文档目录里的目录链接，指到该目录的 index.md 或 README.md；
 * 2. 指向 documentation/ 之外（代码、脚本）的链接，换成 GitHub 的 blob 或 tree 地址。
 */
function siteLinks(md: MarkdownIt) {
  const render =
    md.renderer.rules.link_open ?? ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options))
  md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
    const token = tokens[idx]
    const href = String(token.attrGet('href') ?? '')
    const from = env?.relativePath
    if (href.startsWith('.') && from) {
      const hashAt = href.indexOf('#')
      const path = hashAt < 0 ? href : href.slice(0, hashAt)
      const frag = hashAt < 0 ? '' : href.slice(hashAt)
      const abs = normalize(join(SRC, dirname(from), decodeURI(path)))
      const inside = abs.startsWith(SRC)
      if (inside && existsSync(abs) && statSync(abs).isDirectory()) {
        const index = ['index.md', 'README.md'].find(f => existsSync(join(abs, f)))
        if (index) {
          token.attrSet('href', `${path.endsWith('/') ? path : `${path}/`}${index}${frag}`)
        }
      } else if (!inside && existsSync(abs)) {
        const kind = statSync(abs).isDirectory() ? 'tree' : 'blob'
        token.attrSet('href', `${REPO_URL}/${kind}/${gitRef}/${encodeURI(toPosix(relative(REPO_ROOT, abs)))}${frag}`)
      }
    }
    return render(tokens, idx, options, env, self)
  }
}

export default defineConfig({
  lang: 'zh-CN',
  title: 'aex 文档',
  description: '《现代 C++ 工程实践》配套文档与视频目录',
  base: SITE_BASE,
  srcDir: '../documentation',
  cleanUrls: true,
  lastUpdated: true,
  markdown: {
    config: md => {
      cppTemplateEscapePlugin(md)
      siteLinks(md)
    },
  },
  themeConfig: {
    nav: [
      { text: '组件实践', link: '/video/library/00-weak-ptr/01-callback' },
      { text: '项目实践', link: page(`${LEGACY}/TUTORIAL.md`) },
      { text: '早期课程', items: [
        { text: '视频总表', link: page(`${LEGACY}/video_list.md`) },
        { text: '系列教程', link: page(`${LEGACY}/tutorial/ArgParser/README.md`) },
      ] },
      { text: '阅读指南', link: '/guide/reading' },
      {
        text: '参与贡献',
        items: [
          { text: '编写教材', link: '/guide/authoring' },
          { text: '贡献指南', link: `${REPO_URL}/blob/${gitRef}/CONTRIBUTING.md` },
        ],
      },
      {
        text: 'aex 仓库',
        link: REPO_URL,
      },
    ],
    sidebar,
    search: { provider: 'local' },
    outline: { level: [2, 3] },
    socialLinks: [{ icon: 'github', link: REPO_URL }],
    docFooter: { prev: '上一页', next: '下一页' },
    lastUpdatedText: '最后更新',
    sidebarMenuLabel: '菜单',
    returnToTopLabel: '回到顶部',
    darkModeSwitchLabel: '主题',
    lightModeSwitchTitle: '切换到浅色模式',
    darkModeSwitchTitle: '切换到深色模式',
  },
})
