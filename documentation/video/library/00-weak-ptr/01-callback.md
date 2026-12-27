# 从窗口关了，下载才完成的情况说起

我相信大家一定有过一个这个场景，比如说您写一个网络下载器的客户端。

如果您觉得这五个字对您而言信息密度实在有些庞大，没关系，就是一个PC桌面的，给个URL您能下载到东西的一个软件，很显然，知晓异步的朋友就知道我肯定会把下载的流程放到一个异步的线程中。从而不阻塞咱们的UI线程，毕竟先生，你也不希望你的软件下载个东西把你的界面卡死吧！

所以我们的工作模型可以用一个这样的图表示，请看：

<DownloadThreads />

> 如果您感觉您更喜欢文字：一个执行流，正在默默的处理下载过程：比如说接受远程服务器传过来的二进制，然后写入到本地的文件中并且更新下载进度条；还有一个执行流，正在处理UI界面显示响应，比如说，正在滚动下载列表。

看起来很和谐对吧，但是我们马上想出来一个问题：如果您的用户恰好准备去吃饭，他关掉了界面（这完全合法！），那么问题来了。负责把界面进度条填满的那段代码，这时候还应该运行吗？

> 如果您可以完整的讲述理由，那么这一篇直接跳，不要浪费时间

我们先不讨论问题本身，如果这个事情让您思考的有点烦躁，我们最好拆开来想一想。

## 这种看起来像是通知调用的代码，其实有个名字叫 Callback

我们仔细看一下这个代码模型：我们的一个执行流下载了一部分内容，然后安全的写入到文件后，通知UI界面更新一下进度条。“通知UI界面更新一下进度条”这个代码，我们可以认为是一种叫做**回调**的代码，Callback。

> 看起来就像这样：UI拉起下载，下载回过头来通知UI，执行流看起来回来了一下，所以叫做callback.

## 让我们试试看！

咱们就拿刚才那张照片来试试。您点了一下「下载」，UI 线程弹出一个进度窗口，把下载照片的活儿交给下载线程。等照片下完了，咱们还得把这个窗口里的进度条填到 100%。可这会儿照片才刚开始下呢，所以咱们把更新进度条的那段代码存起来，等收到下载完成的通知再调用它。

下载到一半，您准备去吃饭了，顺手点了一下进度窗口右上角的叉。您关的只是进度窗口，下载器还开着，也没点「取消下载」。这时候 UI 线程已经把进度窗口销毁了，下载线程还在往文件里写数据。

等下载线程把照片存好，通知 UI 线程「照片下完了」，UI 线程就去调用刚才存好的回调。诶，咱们这时候往哪儿填这个 100% 呢？

让我们用代码说明。咱们省掉下载线程，也不用真去下一张照片，光看 UI 线程上发生的事就够了。所以为了让您死少一点脑细胞，笔者决定直接将发生的事情先化简成代码序列。

请您把下面的代码存成 `main.cpp`，从 `main()` 往下读。读到 `on_download_finished` 的时候，您留意一下，哪一行只是把回调存起来，哪一行才调用它？

```cpp
#include <cstdio>
#include <functional>

// 这是一个朴实无华的窗口
struct Window {
    int progress = 0;   // 进度条，0 到 100

    void set_progress(int p) { progress = p; }
    void show() { std::printf("progress: %d%%\n", progress); }   // 咱们把进度打印出来，就不用画进度条了

    ~Window() { std::puts("window closed"); }   // 析构函数：窗口销毁时自动运行
};

void AskForDownload() { /* 好了，下载 */ }


int main() {
    // 咱们把存回调的变量放在花括号外面。
    // 这样，等进度窗口关了，咱们还能找着这个回调。
    std::function<void()> on_download_finished;

    {
        Window window;   // 打开下载照片的进度窗口
        on_download_finished = [&window] {
            window.set_progress(100);
            window.show();
        };

        // 现在你的用户按下了下载

        AskForDownload();

        // 这里Window就销毁了，对应的操作就是我们关闭了窗口
    }

    on_download_finished();   // 相当于 UI 线程收到了照片下载完成的通知，这时才调用回调
}
```

代码里有几样东西可能是您第一次见。

`std::function<void()>` 是一个类型，这种类型的变量能存下一个函数。尖括号里的 `void()` 说的是它存的那个函数不带参数，也不返回值。这里不能写 `auto`，因为 `auto` 要马上初始化，而咱们想把变量先放在花括号外面，进去以后再赋值。

`[] { ... }` 叫 lambda 表达式，就是现写一个函数。方括号里写它要从外面带走什么，`[&window]` 的意思是记住 `window` 这个变量的地址，以后用它。

`~Window()` 是析构函数，名字就是 `~` 加类名，窗口销毁时自动运行。笔者在里面打印一行，好知道窗口是什么时候没的。

还有包住 `Window window;` 的那对花括号。花括号括起来的一段叫作用域，在里面创建的变量，走到右花括号就销毁。咱们把 `window` 放在里面，把回调变量放在外面，就是为了让窗口先销毁、回调后运行。

请您在 `main.cpp` 所在的目录编译，再运行：

```bash
g++ -std=c++23 -Wall -Wextra -g main.cpp -o demo
```

```bash
./demo
```

```text
window closed
progress: 100%
```

先打印 `window closed`，然后回调照样把进度改成了 100%。程序正常退出，什么错都没报。

兄弟们，我知道如果你是一个结果论者，那你可能已经走人了，但是我说别走，其实是有问题的！

我们自己分析一下：窗口已经销毁，回调还在改它的 `progress`，编译器没拦，运行时也没拦。按 C++ 的说法，这已经是未定义行为，意思是标准不再规定程序会怎样，打印 100、打印乱码、崩溃都算正常。这次它恰好没出事，可能是 `window` 占的那块内存还没被别的东西用上。这不说明代码没错。

## 让错误显形

GCC 和 Clang 自带一个内存检查工具，叫 AddressSanitizer。编译时加上 `-fsanitize=address`，它能在程序碰到已经销毁的变量时把问题报出来。请您重新编译运行：

```bash
g++ -std=c++23 -Wall -Wextra -g -fsanitize=address main.cpp -o demo
```

```bash
./demo
```

```text
window closed
=================================================================
==154024==ERROR: AddressSanitizer: stack-use-after-scope on address 0x71454e6f0030 at pc 0x5663dab03d8e bp 0x7ffedc7a54f0 sp 0x7ffedc7a54e0
WRITE of size 4 at 0x71454e6f0030 thread T0
    #0 0x5663dab03d8d in Window::set_progress(int) /tmp/aex-weakptr-eDFJZy/main.cpp:8
    #1 0x5663dab032b2 in operator() /tmp/aex-weakptr-eDFJZy/main.cpp:25
    ...（中间几行是 std::function 内部的调用栈，略）
    #6 0x5663dab03455 in main /tmp/aex-weakptr-eDFJZy/main.cpp:36

Address 0x71454e6f0030 is located in stack of thread T0 at offset 48 in frame
    #0 0x5663dab032f5 in main /tmp/aex-weakptr-eDFJZy/main.cpp:17

  This frame has 3 object(s):
    [48, 52) 'window' (line 23) <== Memory access at offset 48 is inside this variable
SUMMARY: AddressSanitizer: stack-use-after-scope /tmp/aex-weakptr-eDFJZy/main.cpp:8 in Window::set_progress(int)
```

您那边的进程号、地址和文件路径会和这里不一样，行号应该一样。这个无所谓，别慌张。

我们这里，最最重点的主要是看这几处：`stack-use-after-scope` 是这个报错的名字，意思是"作用域结束以后还在用里面的变量"。`#0` 那一行末尾的 `main.cpp:8`，是出事的那一行，也就是 `set_progress` 里的赋值。`'window' (line 23)` 说的是被改的变量叫 `window`，它在第 23 行创建。

咱们把顺序再走一遍。第 23 行，咱们创建了窗口。第 24 行，咱们把回调存了起来。走到第 34 行的右花括号，窗口就销毁了，您也看到了那句 `window closed`。等到第 36 行咱们调用回调的时候，回调还在，可它引用的窗口已经没了。咱们管这样的引用叫作**悬空引用**。

您可能会说，那我在 `window.set_progress(100)` 前面加个 `if`，看看窗口还在不在。还在，咱们就把进度条填满。要是您早就把窗口关了，照片也已经存好了，咱们直接从回调里返回不就行了？

诶，那这个 `if` 里写什么呢？您再看看第 24 行，咱们只给回调留了一个 `window` 的引用。窗口销毁的时候，谁来告诉回调一声呢？

[下一篇，咱们用标准库里的 `std::weak_ptr` 试试看。](./02-ownership.md)
