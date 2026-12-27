import type MarkdownIt from 'markdown-it'

/**
 * 教程正文里有不少没加反引号的 C++ 尖括号，例如 vector<T>、static_cast<int>、#include <cstdint>。
 * Markdown 会把 <T> 当成 HTML 标签，Vue 再因为标签没闭合报错。GitHub 的渲染器只是悄悄吞掉，
 * 所以这些文档在仓库里看着没坏。这里把“不是 HTML 标签的尖括号”转义成普通文本。
 * 做法与 Tutorial_AwesomeModernCPP 的 escape-cpp-templates 一致。
 */

/** 文档里允许出现的 Vue 组件和自定义元素。Anim 是教学动画的嵌入组件，CallbackLab 是 01-callback 的交互实验台。 */
const VUE_COMPONENTS = new Set(['Badge', 'ClientOnly', 'code-group', 'code-pane', 'Anim', 'CallbackLab', 'DownloadThreads'])

const HTML_TAGS = new Set([
  'a', 'abbr', 'article', 'aside', 'audio',
  'b', 'blockquote', 'br', 'button',
  'canvas', 'caption', 'cite', 'code', 'col', 'colgroup',
  'dd', 'del', 'details', 'dfn', 'div', 'dl', 'dt',
  'em', 'embed',
  'figcaption', 'figure', 'footer', 'form',
  'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr',
  'i', 'iframe', 'img', 'input', 'ins',
  'kbd',
  'label', 'li', 'link',
  'mark', 'meta',
  'ol', 'optgroup', 'option', 'output',
  'p', 'picture', 'pre', 'progress',
  'q',
  'rp', 'rt', 'ruby', 's', 'samp', 'section', 'select', 'slot', 'small', 'source', 'span', 'strong', 'sub', 'summary', 'sup',
  'table', 'tbody', 'td', 'tfoot', 'th', 'thead', 'time', 'tr', 'track',
  'u', 'ul',
  'var', 'video',
])

/** 尖括号里是一段类型或表达式，而且不是 HTML 标签名，就当作 C++ 语法。 */
function looksLikeCpp(inner: string): boolean {
  const trimmed = inner.trim()
  if (!trimmed || HTML_TAGS.has(trimmed.toLowerCase())) return false
  // Vue 组件和带连字符的自定义元素不碰，其余都按 C++ 语法处理，包括 <T>、<FileInfo> 这样的类型参数。
  if (VUE_COMPONENTS.has(trimmed) || trimmed.includes('-')) return false
  return /^[A-Za-z_][A-Za-z0-9_:,\s*&.]*$/.test(trimmed)
}

/** 处理一行里行内代码之外的片段。 */
function processLine(line: string): string {
  return line
    .split(/(`[^`]*`)/)
    .map((seg, i) => {
      if (i % 2 === 1) return seg
      return seg.replace(/<([^<>\n]+)>/g, (match, inner: string) =>
        looksLikeCpp(inner) ? `&lt;${inner.trim()}&gt;` : match,
      )
    })
    .join('')
}

/** 渲染前处理源文件：跳过围栏代码块和行内代码，其余位置的 C++ 尖括号转义。 */
function escapeSource(src: string): string {
  let inFence = false
  let fenceChar = ''
  return src
    .split('\n')
    .map(line => {
      const fence = line.match(/^\s*(`{3,}|~{3,})/)
      if (fence) {
        const marker = fence[1]
        if (!inFence) {
          inFence = true
          fenceChar = marker[0]
        } else if (marker[0] === fenceChar) {
          inFence = false
          fenceChar = ''
        }
        return line
      }
      return inFence ? line : processLine(line)
    })
    .join('\n')
}

/** 渲染后兜底：残留的、不是 HTML 标签的尖括号标签也转成文本。 */
function sanitizeHtml(html: string): string {
  return html.replace(/<\/?([a-zA-Z][a-zA-Z0-9:-]*)([^<>]*)>/g, (match, tag: string) => {
    if (HTML_TAGS.has(tag.toLowerCase())) return match
    if (VUE_COMPONENTS.has(tag) || tag.includes('-')) return match
    return match.replace(/^</, '&lt;').replace(/>$/, '&gt;')
  })
}

export function cppTemplateEscapePlugin(md: MarkdownIt): void {
  const render = md.render.bind(md)
  md.render = function (src: string, env?: unknown): string {
    return sanitizeHtml(render(escapeSource(src), env))
  }
}
