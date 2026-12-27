# WeakPtr：换个下载文件，怎么连登录状态也不更新了？

咱们给下载窗口的右上角添一行字，显示您有没有登录。您一打开窗口，咱们就去查登录状态。等结果的工夫您点了下载照片，接着又点了下载视频。等咱们收到登录成功的消息，您往右上角一瞧，怎么还在查询中？

咱们用[上篇手写的弱指针和工厂](./04-manual.md)试试。笔者把更新登录状态和下载进度的代码写进了回调。您想让哪条消息早点到，就在 `main` 里把相应的回调往前挪。

## 登录的回调执行了吗？

请您保留 `weak_ptr.hpp`，把旁边的 `main.cpp` 换成下面的代码。咱们在回调一开始就打印 `received`，等调用了窗口的 `show()` 才能看到 `display`。咱们仍然只用一个线程，从 `get()` 拿到地址到用完为止，中途不再处理别的事件。

```cpp
#include "weak_ptr.hpp"

#include <cstdio>
#include <functional>

class Window {
public:
    WeakPtr<Window> for_progress() { return factory_.get_weak_ptr(); }
    WeakPtr<Window> for_login() { return factory_.get_weak_ptr(); }

    void switch_download() { factory_.invalidate(); }
    void show(const char* message) { std::printf("display: %s\n", message); }

private:
    WeakPtrFactory<Window> factory_{this};
};

using Callback = std::function<void(const char*)>;

Callback MakeCallback(WeakPtr<Window> weak) {
    return [weak](const char* message) {
        std::printf("received: %s\n", message);
        if (auto* window = weak.get()) {
            window->show(message);
        }
    };
}

int main() {
    Callback login;
    Callback video;
    {
        Window window;
        window.show("checking login");
        login = MakeCallback(window.for_login());
        auto photo = MakeCallback(window.for_progress());

        window.switch_download();
        video = MakeCallback(window.for_progress());
        video("video 20%");
        photo("photo 100%");
        login("signed in");
    }
    std::puts("window closed");
    video("video 100%");
    login("signed out");
}
```

请您在 `main.cpp` 所在的目录里编译运行：

```bash
g++ -std=c++23 -Wall -Wextra main.cpp -o demo
./demo
```

```text
display: checking login
received: video 20%
display: video 20%
received: photo 100%
received: signed in
window closed
received: video 100%
received: signed out
```

您看视频刚下到 20%，照片就下完了。咱们没看到 `display: photo 100%`，进度条还好好的。可您再往下读，`received: signed in` 后面怎么紧跟着 `window closed`？

您把 `login("signed in");` 挪到 `window.switch_download();` 前面，咱们重新编译运行就能看到 `display: signed in` 了。请您把登录回调挪回原处，咱们顺着 `for_login()` 和 `for_progress()` 往里看。

咱们特意写了两个函数，最后找的却是同一个 `factory_`。咱们给登录回调要弱指针时，工厂就已经建好了 `State`。等咱们给照片要弱指针，工厂手里已经有了 `State`，哪用得着再建一个呀？您一切到视频，咱们就把两个回调共用的 `target` 清空了。

## 同一个窗口能放两个工厂吗？

笔者想让照片和视频轮流用进度条，至于右上角的登录状态，您换多少次下载文件都不碍事。那咱们就给登录回调单独放一个工厂。您看两个工厂初始化时传的都是 `this`，咱们还是只有一个窗口。

请您把 `class Window` 到它末尾的 `};` 整段换掉。咱们让两个函数各找各的工厂，等您切换下载时，就只调用 `progress_factory_` 的 `invalidate()`。下面的 `MakeCallback` 和 `main` 都不用改。

```cpp
class Window {
public:
    WeakPtr<Window> for_progress() { return progress_factory_.get_weak_ptr(); }
    WeakPtr<Window> for_login() { return login_factory_.get_weak_ptr(); }

    void switch_download() { progress_factory_.invalidate(); }
    void show(const char* message) { std::printf("display: %s\n", message); }

private:
    WeakPtrFactory<Window> progress_factory_{this};
    WeakPtrFactory<Window> login_factory_{this};
};
```

咱们用刚才的命令重新编译运行，您对照着看，哪儿多了一行？

```text
display: checking login
received: video 20%
display: video 20%
received: photo 100%
received: signed in
display: signed in
window closed
received: video 100%
received: signed out
```

这回咱们看到了 `display: signed in`。两个 `State` 里原本填着相同的窗口地址，咱们清空照片的 `target`，可没动过登录的 `target`。视频呢？切换以后咱们才去取视频的弱指针，进度条的工厂这才给它新建了一个 `State`。

您再看 `window closed` 后面的两行。咱们特意把 `video` 和 `login` 留在花括号外面，关窗后又各调用了一次。刚才还都能改窗口的两个回调，现在都只打印了 `received`。因为咱们走出那对花括号时，窗口里的两个工厂都析构了，各自调用了一次 `invalidate()`。

## 什么时候用不着 WeakPtr？

您还记得[第三篇压缩包下载完成的回调](./03-state.md)吗？咱们还没调用 `get()` 就打印了 `download finished`，所以关了窗口照样能打印。要是您还想把照片存到硬盘上，笔者也会把保存文件的代码放在检查窗口之前。否则您刚切到视频，照片下完了，咱们一看 `get()` 返回空指针就从回调里退出来，照片可就白下了。

您要是想让照片别再下载了，就得看看下载任务提供了什么取消操作。咱们这个小程序连网络请求都没发，只演示了消息到了以后咱们还能不能改窗口。

您再回头看看 `window.show("checking login");`。咱们刚创建好窗口就要改右上角那行字，直接调用就行了。
