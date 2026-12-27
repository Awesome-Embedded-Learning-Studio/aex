# 参与 aex

您可以在 GitHub 上提 Issue，反馈您在使用 aex 或阅读[配套教材](documentation/index.md)时遇到的问题。请附上相关代码或段落的链接，说明实际结果与您的预期有何不同。

您可以直接提交 Pull Request 修正错字或失效链接。如果您要更正技术说明，请附上参考资料或能复现问题的例子。如果您改了库代码或示例，请写明运行了哪些测试或实验，结果如何。

建议您在改动库的公开接口或新增教材前，通过 Issue 和维护者讨论您的使用场景。

## 在本地预览教材

您可以按[教材阅读指南](documentation/guide/reading.md)试跑现有示例，或参考[教材编写指南](documentation/guide/authoring.md)补充您设计的实验。

您需要安装 Node.js 和 pnpm。请您在仓库根目录依次运行以下命令，然后在浏览器中打开终端显示的地址，查看修改后的页面。

```bash
pnpm install
pnpm docs:dev
```
