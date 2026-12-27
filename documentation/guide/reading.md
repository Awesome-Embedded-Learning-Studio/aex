# 跟着教材写代码

您可以直接跟着组件实践的正文写代码。把代码保存到文中指定的文件后，用支持 C++23 的 `g++` 编译并运行示例，对照文章里的输出。您不用构建整个库。只有到了工程实践，您才需要按项目说明构建工程并运行相关测试。

## 从下载窗口读起

您可以从 `WeakPtr` 系列的[关窗实验](../video/library/00-weak-ptr/01-callback.md)开始。看看窗口和回调各自的作用域，再把调用回调的那行代码移到窗口关闭之前，比较两次运行的结果。

想弄清谁能决定窗口的寿命，您可以直接[对比几种管理窗口所有权的办法](../video/library/00-weak-ptr/02-ownership.md)。试用 `std::weak_ptr` 的时候，看看关窗前后，咱们调用 `lock()` 分别拿到了什么。

## 从中途接着写

如果您想保留窗口又让旧回调失效，可以从空的 `main.cpp` 写起。跟着正文[用 `std::shared_ptr` 管理回调共用的状态](../video/library/00-weak-ptr/03-state.md)，您就能看到照片和视频都下载完了，却只有视频的回调改了进度条。

如果您想[手写 `weak_ptr.hpp`](../video/library/00-weak-ptr/04-manual.md)，请保留上篇 `main.cpp` 里从 `class Window` 到文件末尾的代码。换上自己写的头文件后，您可以用同一组下载操作检查结果，再用调试器看看最后一个弱指针什么时候释放状态对象。

有了您手写的 `weak_ptr.hpp`，您就可以[复现切换下载后登录状态不再更新的问题](../video/library/00-weak-ptr/05-integration.md)。按文中的方法修复后，您再切换一次下载，看看登录回调能不能更新窗口、照片的回调还能不能改动进度条。

## 查找早期项目

您可以在[早期视频总表](../video/legacy/video_list.md)里找视频，再按项目名查找[早期示例目录](../../example/video/legacy/)里的代码。比如读[目录扫描器的讲解稿](../video/legacy/TUTORIAL.md)时，您可以对照 [DirScanner 工程](../../example/video/legacy/DirScanner/)。
