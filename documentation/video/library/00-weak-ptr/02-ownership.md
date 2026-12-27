# 为了让回调知道窗口还在不在，咱们得把窗口也共享出去吗？

[上篇末尾](./01-callback.md)提到的 `std::weak_ptr`，这回咱们就拿它来写那个 `if`。照片下完了，咱们调用 `weak.lock()`，试着拿一份指向窗口的 `shared_ptr`。拿到了，咱们就填进度条。要是窗口已经销毁了，拿到的就是个空的 `shared_ptr`。

请您另建一个 `main.cpp`。咱们还按上回的顺序来，您先关窗，照片后下完。不过您留意一下咱们创建窗口的那行代码。上回写的是 `Window window;`，怎么这回换成了 `std::make_shared<Window>()`？

```cpp
#include <cstdio>
#include <memory>

struct Window {
    int progress = 0;

    void set_progress(int p) { progress = p; }
    void show() const { std::printf("progress: %d%%\n", progress); }
    ~Window() { std::puts("window closed"); }
};

int main() {
    auto window = std::make_shared<Window>(); // 欸？怎么成shared了？
    std::weak_ptr<Window> weak = window; // 哦，原来我们要用，就的从shared的window上借
    auto photo_finished = [weak] {
        auto w = weak.lock();   // 收到下载完成通知，这时才去要窗口
        if (w) {
            w->set_progress(100);
            w->show();
        } else {
            std::puts("window gone");
        }
    };

    std::puts("closing window");   // 您点了进度窗口右上角的叉
    window.reset();                // UI 这边不再持有窗口
    std::puts("reset returned");

    photo_finished();              // 照片现在才下完
}
```

您看，咱们用 `std::make_shared` 创建了窗口，交给 `window` 这个 `shared_ptr` 管。咱们写 `[weak]`，让回调只保存一份弱指针，它不会让窗口多活一会儿。那咱们调用 `window.reset()` 的时候，能看到析构函数打印的 `window closed` 吗？

请您在 `main.cpp` 所在的目录里编译：

```bash
g++ -std=c++23 -Wall -Wextra main.cpp -o demo
```

然后运行：

```bash
./demo
```

```text
closing window
window closed
reset returned
window gone
```

这次 `window.reset()` 一执行，最后一份持有窗口的 `shared_ptr` 就放手了。等照片下完，咱们照样进了回调，只是 `if (w)` 没进去。上回没写出来的那个 `if`，现在咱们写出来了。

## 那我原来那个 `Window window` 呢？

两次都跑对了。可您要是把 `main()` 的第一行改回 `Window window;`，紧挨着的 `std::weak_ptr<Window> weak = window;` 就编译不过了。

您平时写下载器，窗口也未必是个局部变量。比如咱们让应用程序 `Application` 独自管理进度窗口，用户点了叉，就由它销毁窗口。那咱们很可能会这么写：

```cpp
struct Application {
    std::unique_ptr<Window> window = std::make_unique<Window>();

    void close_window() { window.reset(); }
};
```

这里的 `unique_ptr` 独占窗口。只要窗口还归它管，咱们一调用 `close_window()`，窗口就会在 `reset()` 里销毁。下载模块可以借用窗口，但它没法要求应用程序等照片下完了再销毁窗口。

可咱们也没法直接从这个 `unique_ptr` 得到一个 `std::weak_ptr<Window>`。没有这样的接口！这下就晾在这里了。

## 咱们让 `w` 多留一会儿

刚才两次实验，您关窗的时候，回调要么还没执行，要么已经返回了。咱们都没试过 `w` 还在的时候，应用程序放掉自己的那份 `shared_ptr` 会怎么样。

请您保留开头的头文件和 `Window`，不用把上面的 `Application` 写进去。咱们把 `main()` 换成下面这段。为了能亲手决定什么时候放掉 `w`，笔者把回调里的 `lock()` 拿到外面来了。

```cpp
int main() {
    auto window = std::make_shared<Window>();   // 应用程序持有的那一份
    std::weak_ptr<Window> weak = window;
    auto w = weak.lock();                       // 模拟回调刚刚拿到了窗口

    window.reset();
    std::puts("window.reset() returned");

    // 这个是回调触发的一个Reset
    w.reset();                                  // 模拟回调用完了窗口
    std::puts("w.reset() returned");
}
```

咱们重新编译运行。您猜，`window closed` 会出现在第一句 `returned` 之前，还是夹在两句 `returned` 中间？

```text
window.reset() returned
window closed
w.reset() returned
```

应用程序那边的 `window.reset()` 都执行完了，窗口对象还在。等咱们把 `w` 也放掉，析构函数才打印了 `window closed`。

所以您问，下载模块现在也能决定用户什么时候关窗了吗？当然不能。用户点了叉，还是应用程序处理关窗请求。可**窗口对象什么时候销毁**，现在还得看回调手里的 `w` 什么时候放掉。这就是咱们刚才改用共享所有权以后，程序里实际发生的变化。

所以，这就是一个非常严峻的问题：`std::weak_ptr`能从形式上解决问题嘛？可以，而且内存模型第一反应上看，还真看起来没啥问题，可惜禁不起推敲。我们本来就没想让对象成为共享的，却因为这个违反了我们的意图，这个解决方案，**不行！**

## 咱们到底想共享什么？

回调想知道的其实就一件事：我现在还能拿到窗口的地址吗？这个对象是否有效呢？我们其实并不想知道我们对象本身是可以共享的。`std::weak_ptr`的提出本身是针对`std::shared_ptr`的循环引用引入的，所以用在这个地方上表征“对象是否有效”，本身就是一种错误的语义实现

那咱们把窗口留给 `Application`，另外找个地方存一份窗口地址。下载进度、下载完成、下载出错这几个回调都到同一个地方取。窗口开始析构时，咱们把那里的地址清空。晚到的回调读到空指针，直接返回就好了。这样一来，咱们可以让窗口和回调**共享那份记录窗口地址的状态**。哪怕最后一个回调明天才销毁，多留到明天的也只是那份状态。

那这份状态放在哪儿，才能让窗口按时销毁，回调又能在关窗以后读到那个空指针呢？[下一篇咱们动手写一个弱指针工厂 `WeakPtrFactory`](./03-state.md)。
