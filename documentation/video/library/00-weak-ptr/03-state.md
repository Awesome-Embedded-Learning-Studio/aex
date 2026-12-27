# WeakPtr：关了窗口，回调还能取到地址吗？

[上篇咱们试过 `std::weak_ptr`](./02-ownership.md)。可您要是跟第一篇一样，在花括号里写了个 `Window window;`，出了花括号就得销毁窗口。咱们能不能照旧这么写，还让晚到的回调知道窗口已经没了？

## 回调里已经存了一份地址，咱们怎么改？

咱们让回调按值保存一个 `Window*`。哪怕咱们随后把手里的指针置空，回调里的副本也没变。那就让几个回调去同一个地方取地址，等您关窗，咱们清掉那里的地址就行了。

笔者把存地址的对象叫作 `State`，用模板参数 `T` 表示窗口这类目标对象的类型。您新建一个空的 `main.cpp`，按顺序写入下面的各段 C++ 代码。

```cpp
#include <cassert>
#include <cstdio>
#include <functional>
#include <memory>

template <class T>
struct State {
    T* target;
};
```

要是咱们把 `State<Window>` 直接放在窗口里，等您关了窗口，回调连地址清没清掉都无从得知。您看下面 `shared_ptr` 尖括号里的类型，咱们让它管的是 `State<T>`。哪怕回调还留着一份指向 `State` 的智能指针，咱们也能按时销毁窗口。

咱们给回调一个 `WeakPtr`，让它通过 `get()` 取地址。那咱们从哪儿拿到第一份 `WeakPtr`？您看 `friend` 那一行。笔者把工厂 `WeakPtrFactory<T>` 声明为友元，工厂就能调用下面的私有构造函数了。

```cpp
template <class T>
class WeakPtrFactory;

template <class T>
class WeakPtr {
public:
    T* get() const noexcept {
        return state_ ? state_->target : nullptr;
    }

private:
    friend class WeakPtrFactory<T>;

    explicit WeakPtr(const std::shared_ptr<State<T>>& state) : state_(state) {}

    std::shared_ptr<State<T>> state_;
};
```

您复制一份 `WeakPtr`，编译器会帮咱们复制里面的 `shared_ptr`。您顺着两份弱指针各自的 `state_` 找过去，找到的却是同一个 `target`。如果您把弱指针移给另一个对象，原来的 `state_` 就空了，所以 `get()` 还得判断 `state_` 本身有没有值。

## 关窗的时候，谁来清掉地址？

咱们给窗口放一个弱指针工厂，把窗口地址存在工厂的 `target_` 里。等您头一回调用 `get_weak_ptr()`，工厂才用这个地址创建 `State`。您再要几个弱指针，它们就都能读到同一份地址了。

```cpp
template <class T>
class WeakPtrFactory {
public:
    explicit WeakPtrFactory(T* target) : target_(target) {}

    WeakPtrFactory(const WeakPtrFactory&) = delete;
    WeakPtrFactory& operator=(const WeakPtrFactory&) = delete;
    WeakPtrFactory(WeakPtrFactory&&) = delete;
    WeakPtrFactory& operator=(WeakPtrFactory&&) = delete;

    WeakPtr<T> get_weak_ptr() {
        if (!state_) {
            state_ = std::make_shared<State<T>>(target_);
        }
        return WeakPtr<T>(state_);
    }
```

笔者把工厂的复制和移动都禁了。比如咱们要是把窗口连同工厂一起移到别处，工厂里的 `target_` 可不会自己改成新窗口的地址。

等您关窗，咱们让工厂调用 `invalidate()`。如果只写最后那句 `state_.reset()`，工厂倒是放下了手里的 `shared_ptr`，可回调还留着一份呢！所以咱们得趁工厂还找得到这个 `State`，把里面的窗口地址清掉。

```cpp
    void invalidate() noexcept {
        if (state_) {
            state_->target = nullptr;
            state_.reset();
        }
    }

    ~WeakPtrFactory() { invalidate(); }

private:
    T* target_;
    std::shared_ptr<State<T>> state_;
};
```

请您接着往下写。咱们用 `this` 把窗口自己的地址交给工厂，等到窗口开始析构，咱们就让工厂清掉地址。

```cpp
struct Window {
    WeakPtrFactory<Window> factory{this};

    ~Window() {
        factory.invalidate();
        std::puts("window closed");
    }
};

int main() {
    std::function<void()> photo_finished;
    {
        Window window;
        auto weak = window.factory.get_weak_ptr();
        photo_finished = [weak] {
            std::puts(weak.get() ? "window open" : "window gone");
        };
        photo_finished();   // 窗口还开着，试一次
    }
    photo_finished();       // 同一个回调，关窗后再试一次
}
```

请您编译这份 `main.cpp`：

```bash
g++ -std=c++23 main.cpp -o weak-ptr
```

```bash
./weak-ptr
```

```text
window open
window closed
window gone
```

第二次调用的时候，咱们还能进回调，`weak.get()` 却已经取不到窗口地址了。您把这两次调用和第一篇的右花括号对照一下，咱们可没让窗口多活一会儿。

## 那咱们不关窗口呢？

您可能会想，既然咱们已经检查过窗口还在，回调拿到地址就可以放心填进度条了吧？

不过这回笔者想给咱们的下载器加一个小小的功能。您总不能一次只能下载一个文件吧？咱们试试同时下载一张照片和一段视频。

为了方便，咱们在窗口里只做一个进度条。您在下载列表里点哪个文件，进度条就显示哪个文件的下载进度。您从照片切到视频，只是换了一项看，可没取消照片的下载。

刚才为了试试弱指针，咱们在回调里只打印了窗口还在不在。这回咱们把第一篇更新进度条的代码加回来。照片下完了，回调只要能拿到窗口地址，就把进度条填到 100%。请您看看下面这个过程：

<DownloadThreads scene="switch" />

您看，UI 线程收到「照片下完了」的通知时，视频还只下了 20%。马上就要执行照片的回调了。您觉得，这个时候它还应该把进度条填满吗？

别忘了，咱们这次可从头到尾都没有关闭窗口！

让我们用代码说明。请您保留刚写好的 `State`、`WeakPtr` 和 `WeakPtrFactory`，从 `struct Window` 开始到文件末尾换成下面这段。咱们把文件名也打印出来，看看两次 `show()` 打印的都是谁的进度。

```cpp
struct Window {
    const char* file = "photo";
    int progress = 0;
    WeakPtrFactory<Window> factory{this};

    void show() { std::printf("%s: %d%%\n", file, progress); }
    ~Window() { factory.invalidate(); }
};

int main() {
    Window window;
    auto photo = window.factory.get_weak_ptr();
    auto photo_finished = [photo] {
        if (auto* w = photo.get()) {  // 咱们还和刚才一样，先检查窗口在不在
            w->progress = 100;
            w->show();
        }
    };

    window.file = "video";   // 您点了视频，进度条还是原来那一根
    window.progress = 20;
    window.show();
    photo_finished();        // UI 线程收到了照片下载完成的通知
}
```

请您用刚才的命令重新编译运行：

```text
video: 20%
video: 100%
```

咱们下完的是照片，怎么倒把视频的进度条填满了？

请您回头看看 `photo.get()`。咱们关过窗口吗？没有。工厂也没清掉地址，所以回调顺利进了 `if`。可咱们改 `w->progress` 的时候，`w->file` 早就换成了 `"video"`。这里没有悬空指针，咱们拿到的确实是原来的窗口，只是它正在显示另一项下载的进度。

## 窗口还开着，能不能让照片的弱指针提前失效？

如果您的下载任务本来就有编号，咱们可以在创建回调时记下照片的编号，填进度条之前跟窗口当前显示的任务编号比一比。只要旧消息还有可能回来，就别把旧编号分给新任务。光比文件名可不行，您也许取消以后又下载了同一张照片呢。

不过您看，咱们刚才已经写了一个能让 `photo.get()` 返回空指针的函数。谁说 `invalidate()` 非得等到关窗才能调用呀？

请您在 `window.file = "video";` 的正上方加一行 `window.factory.invalidate();`，再编译运行一次。这回咱们只看到一行 `video: 20%`。照片还是下完了，回调也照样执行，只是这回它进不了 `if` 了。

咱们可以对照一下 [Chromium 的 `base::WeakPtr`](https://raw.githubusercontent.com/chromium/chromium/main/base/memory/weak_ptr.h)。咱们调用工厂的 `GetWeakPtr()` 取得弱指针。等您调用了 `InvalidateWeakPtrs()`，工厂之前发出去的弱指针就都失效了。您再调用一次 `GetWeakPtr()`，拿到的新弱指针还可以指向原来的窗口。

您看 Chromium 的 `WeakPtr`，它把目标地址和判断是否有效的标志分开存放。解引用和使弱指针失效的操作得在同一条执行序列上完成。为了让咱们在一个线程里看清楚旧回调读到了什么，笔者另写了个简化版，直接把共享的地址清空来表示失效。

## 给视频发弱指针时，照片的回调读哪儿？

咱们把共用一个 `State` 的弱指针叫作一代。您切到视频时，工厂刚让照片这一代失效。那咱们怎么给视频的回调一个能用的弱指针？

那咱们只清地址，等视频来要弱指针时再把地址填回去呢？您从照片的 `get()` 往回找，它读的恰好也是咱们刚填回去的地方。这篇末尾咱们就试试这个写法。

有了 `reset()`，等咱们给视频要弱指针时，工厂就又走进 `if (!state_)` 了。工厂拿自己一直留着的 `target_` 创建新的 `State`，照片的回调还守着原来那个，读出来的仍然是空指针。

> 每一代的第一个弱指针都得用 `make_shared` 动态分配内存。您一直留着旧回调，旧状态占的内存也就一直没法释放。用到自己的项目里，咱们还得考虑能用多少内存、分配失败怎么办。

## 照片下完了，进度条该不该动？

请您再从 `struct Window` 开始替换到文件末尾，前面的工厂和弱指针仍然保留。这回咱们把切换时加的那行 `invalidate()` 放进 `switch_download()`，再给视频也写一个回调，看看新旧回调各自能不能拿到窗口。

```cpp
class Window {
public:
    WeakPtr<Window> weak_ptr() { return factory_.get_weak_ptr(); }

    void switch_download() { factory_.invalidate(); }

    void show_finished(const char* file) {
        std::printf("progress: %s 100%%\n", file);
    }

    ~Window() {
        factory_.invalidate();
        std::puts("window closed");
    }

private:
    WeakPtrFactory<Window> factory_{this};
};
```

您可能想问，工厂的析构函数里已经写了 `invalidate()`，怎么咱们又写了一遍？因为得等咱们执行完 `~Window()` 的函数体，才轮到工厂的析构函数。笔者希望一进 `~Window()`，旧回调就拿不到窗口的地址了。等咱们走到工厂的析构函数，它手里已经没有状态了。

以后您给窗口添成员，笔者建议把 `factory_` 留在最后。因为成员按声明的逆序析构，咱们这样写就能让工厂赶在其他成员之前析构。

咱们把创建回调的代码放进 `MakeCallback()`。您看 `if` 的位置，下载完成的消息照常打印，等到要改进度条了，回调才去取窗口地址。

```cpp
auto MakeCallback(WeakPtr<Window> weak, const char* file) {
    return [weak, file] {
        std::puts("download finished");
        if (auto* window = weak.get()) {
            window->show_finished(file);
        }
    };
}
```

咱们在这里拿到的是裸指针，跟 `lock()` 成功后拿到的 `shared_ptr` 不一样，咱们拿着它也没法让窗口多活一会儿。笔者只在一个线程里运行这段代码，从取地址到用完地址也不允许重入。比如您取完地址又去处理窗口事件，恰好在里面关了窗口，回来再用刚才的地址就晚了。

> 您看捕获列表里的 `file`，咱们按值复制的也只是个地址。下面传进去的都是字符串字面量，所以这些字符在程序结束前都还在。要是您传入临时字符串的 `c_str()`，等咱们执行回调时，那个地址就可能已经失效了。

咱们给照片的回调传一个 `photo`。笔者另外留了两个弱指针，`copy` 是从 `photo` 复制来的，`another` 是重新向工厂要的。您看这时候它们都指向哪个窗口。

```cpp
int main() {
    std::function<void()> on_download_finished;
    {
        Window window;
        auto photo = window.weak_ptr();
        auto copy = photo;
        auto another = window.weak_ptr();
        auto photo_finished = MakeCallback(photo, "photo");
        assert(photo.get() == &window);
        assert(copy.get() == &window);
        assert(another.get() == &window);
```

咱们切换到视频，等拿到 `video` 了，再回头看照片的那几个弱指针。您留意一下，哪怕 `another` 是单独向工厂要的，它读的也是 `photo` 那一代的状态。

```cpp
        window.switch_download();
        auto video = window.weak_ptr();
        assert(video.get() == &window);
        assert(photo.get() == nullptr);
        assert(copy.get() == nullptr);
        assert(another.get() == nullptr);

        auto video_finished = MakeCallback(video, "video");
        std::puts("photo:");
        photo_finished();
        std::puts("video:");
        video_finished();
```

咱们再下个压缩包，这次没等下载完就关了窗口。您看最后那句 `on_download_finished()`，笔者把它放在了花括号外面。

```cpp
        window.switch_download();
        on_download_finished = MakeCallback(window.weak_ptr(), "archive");
    }
    on_download_finished();
}
```

请您在 `main.cpp` 所在的目录里，用支持 C++23 的 g++ 编译：

```bash
g++ -std=c++23 main.cpp -o weak-ptr
```

然后咱们运行程序：

```bash
./weak-ptr
```

```text
photo:
download finished
video:
download finished
progress: video 100%
window closed
download finished
```

您从 `photo:` 往下读，照片下完了，紧接着就到了 `video:`。咱们还没关窗口，可照片的回调已经读不到地址了。等咱们看到最后一行 `download finished`，连窗口都关了。咱们模拟了三次下载，只有视频改了进度条。

## 把窗口地址填回去试试

咱们暂时让工厂留着旧状态。请您在 `invalidate()` 里注释掉 `state_.reset();`，保留上一行清空地址的代码。然后咱们改 `get_weak_ptr()`，在 `return WeakPtr<T>(state_);` 的正上方加一行 `state_->target = target_;`。这样您每要一次弱指针，工厂就把窗口的地址写回去一次。

为了看清照片的回调能不能改进度条，请您在 `main()` 的 `auto video = window.weak_ptr();` 正下方插入 `if (photo.get()) { photo_finished(); return 1; }`。咱们趁窗口还开着的时候调用旧回调，等它改完进度条就可以退出了。

请您用刚才的命令重新编译。咱们再运行程序就能看到照片的进度了：

```text
download finished
progress: photo 100%
window closed
```

咱们明明清过一次地址，照片的回调却又把进度条填满了。因为工厂还留着原来的 `State`，给视频取弱指针时就跳过了 `make_shared`。您刚加的那行赋值，连照片那一代读到的地址也一起改回来了。咱们从 `return 1` 提前退出，窗口的析构函数照常打印了 `window closed`。

请您删掉刚加的 `if` 和写回地址的那行赋值，取消 `state_.reset();` 的注释。咱们重新编译运行，又能看到 `progress: video 100%` 了。

您再看最后一次下载。咱们已经关了窗口，压缩包的回调却还得读 `State`，才能知道地址已经清空了。要是去掉了 `shared_ptr`，换成[咱们自己给状态对象计数](./04-manual.md)，什么时候才能释放它呢？
