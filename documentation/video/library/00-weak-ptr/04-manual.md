# WeakPtr：咱们自己给状态对象计数

[上篇咱们把下载从照片切到了视频](./03-state.md)。照片的回调再去读 `State` 里的窗口地址，读到的就是空指针。可要是咱们切换下载时顺手把 `State` 也删了，回调上哪儿读这个空指针去呢？

上篇有 `std::shared_ptr` 替咱们管着 `State` 的寿命。这回您在 `main.cpp` 旁边新建一个空的 `weak_ptr.hpp`，从下面的 `#pragma once` 开始，一段接一段写到工厂的右花括号。咱们写完再去改 `main.cpp`。

## 第一个弱指针拿到手，怎么就有两份了？

咱们怎么知道还有多少个对象持有同一个 `State` 呢？笔者给它添了个引用计数 `refs`。咱们让工厂创建状态时就给工厂算上一份，所以 `refs` 从 1 开始。

```cpp
#pragma once

#include <cstddef>
#include <cstdlib>
#include <limits>
#include <utility>

template <class T>
struct State {
    T* target;
    std::size_t refs = 1;
};

template <class T>
class WeakPtrFactory;
```

您看最后两行，咱们在这里声明了工厂这个类模板，好在 `WeakPtr` 里把对应的工厂列为友元。这样工厂就能把状态地址传给下面这个私有构造函数了。

```cpp
template <class T>
class WeakPtr {
    friend class WeakPtrFactory<T>;

    State<T>* state_ = nullptr;

    explicit WeakPtr(State<T>* state) noexcept : state_(state) {
        if (state_) {
            if (state_->refs == std::numeric_limits<std::size_t>::max()) {
                std::abort();
            }
            ++state_->refs;
        }
    }
```

咱们给第一个弱指针 `photo` 也算上一份，计数就到 2 了。笔者在加一之前查了一下 `std::size_t` 的上限。要是已经到了上限，咱们再加一可就变成 0 了，所以这里直接用 `std::abort()` 终止程序。

那咱们什么时候减一呢？咱们切换下载时得替工厂减一次，等弱指针析构了也得减一次。笔者把减计数的代码放在 `release()` 里，等计数减到了 0，咱们才删掉 `State`。您看 `delete` 后面跟的是 `state`，咱们可没去删窗口。

```cpp
    static void release(State<T>* state) noexcept {
        if (state && --state->refs == 0) {
            delete state;
        }
    }

public:
    WeakPtr() noexcept = default;

    T* get() const noexcept {
        return state_ ? state_->target : nullptr;
    }

    ~WeakPtr() { release(state_); }
```

您要是只写了 `WeakPtr<Window> weak;`，咱们连一个状态都没拿到，`state_` 自然也就空了。等会儿照片失效了，您调用 `photo.get()` 也会拿到空指针，可那时候空的是 `state_->target`。咱们销毁 `photo` 时还得减一。

## 复制和移动都要加一吗？

咱们在 `main` 里写了 `auto copy = photo;`，可没再找工厂要弱指针呀。要是只复制 `state_` 里的地址，咱们可就漏算了 `copy`。笔者让复制构造函数也去调用刚才那个私有构造函数。

```cpp
    WeakPtr(const WeakPtr& other) noexcept : WeakPtr(other.state_) {}

    WeakPtr(WeakPtr&& other) noexcept
        : state_(std::exchange(other.state_, nullptr)) {}
```

现在咱们复制完，计数就到 3 了。您再看移动构造函数，`std::exchange` 把原来的地址交给了新弱指针，同时也清空了 `other.state_`。因为没有多出一个持有状态的弱指针，咱们不用改计数，等 `other` 析构时也就没什么可减的了。

可要是咱们已经有了 `copy`，又想把视频的弱指针赋给它呢？笔者把赋值运算符的形参 `other` 写成了按值传递，您看看交换完地址以后，谁拿到了 `copy` 原来的状态？

```cpp
    WeakPtr& operator=(WeakPtr other) noexcept {
        std::swap(state_, other.state_);
        return *this;
    }
};
```

下面咱们在纸上推一遍赋值，您不用改 `main`，免得影响后面调试的结果。比方说咱们写 `copy = video;`，形参 `other` 复制了 `video`，视频那边多了一份。等咱们把两个地址一交换，`copy` 拿到了视频的状态，`other` 拿到了照片的状态。等 `other` 析构了，照片那边就少了一份。

您再想想 `another = std::move(copy);` 会怎么样。这回咱们用移动构造函数把 `copy` 的状态地址交给了 `other`，视频的计数没变。等咱们交换完地址再销毁 `other`，照片的计数又减了 1，因为 `another` 原来拿的也是照片的状态。

## 工厂减一次计数，照片就失效了吗？

咱们把工厂也写进头文件。笔者仍然不让工厂复制或移动。要是连窗口带工厂一起搬了家，工厂里存的 `target_` 可不会自己改成新窗口的地址。

```cpp
template <class T>
class WeakPtrFactory {
public:
    explicit WeakPtrFactory(T* target) noexcept : target_(target) {}

    WeakPtrFactory(const WeakPtrFactory&) = delete;
    WeakPtrFactory& operator=(const WeakPtrFactory&) = delete;
    WeakPtrFactory(WeakPtrFactory&&) = delete;
    WeakPtrFactory& operator=(WeakPtrFactory&&) = delete;

    WeakPtr<T> get_weak_ptr() {
        if (!state_) {
            state_ = new State<T>{target_};
        }
        return WeakPtr<T>(state_);
    }
```

您顺着 `get_weak_ptr()` 走一遍。咱们第一次给照片要弱指针，走到 `new` 才有了开头算的那 1 份。等您再要一个 `another`，工厂手里已经有了状态，咱们直接走到 `return` 就给同一个状态加了 1。

要是咱们切到视频时只减一，照片的回调还拿着一份，照样能读出窗口地址。您留意一下下面的两个 `nullptr` 分别写到了哪儿。

```cpp
    void invalidate() noexcept {
        if (state_) {
            state_->target = nullptr;
            WeakPtr<T>::release(std::exchange(state_, nullptr));
        }
    }

    ~WeakPtrFactory() { invalidate(); }

private:
    T* target_;
    State<T>* state_ = nullptr;
};
```

咱们清掉照片那一代共用的窗口地址以后，再把工厂的 `state_` 置空，拿换出来的旧地址去减一。下次您给视频要弱指针，工厂就得另建一个 `State` 了。要是咱们把 `target_` 填回照片那个 `State`，照片的回调可就又能改进度条了！

可您要是已经把 `get()` 的结果存进了局部变量，工厂还能清掉它吗？咱们清空了 `State` 里的地址，手里的副本却没变。笔者这里只用一个线程，而且从取地址到用完为止，咱们都不再处理可能关窗或切换下载的事件。

> 咱们每换一代都得在堆上分配状态对象，笔者没处理分配失败后怎么继续运行。

## 窗口关了，谁还拿着压缩包的状态？

头文件写完了。请您打开上篇的 `main.cpp`，咱们从 `class Window` 开始一直到文件末尾都不动，只把它前面的内容换成下面几行：

```c++
#include "weak_ptr.hpp"

#include <cassert>
#include <cstdio>
#include <functional>
```

咱们仍然把 `on_download_finished();` 留在窗口那对花括号外面。请您在 `main.cpp` 所在的目录里用支持 C++23 的 `g++` 编译。笔者加了 `-O0 -g`，这样咱们待会儿就能在调试器里看计数了。

```bash
g++ -std=c++23 -O0 -g main.cpp -o weak_ptr
```

咱们再运行程序：

```bash
./weak_ptr
```

您看看哪一次下载改了进度条。咱们应该只看到一行 `progress: video 100%`，等窗口关了才会看到最后一次 `download finished`。

咱们给 `main.cpp` 里第一次 `window.switch_download();` 打个断点，停在这句还没执行的时候。您在调试器里展开 `photo.state_` 看看 `refs` 是多少。咱们把工厂和 `photo`、`copy`、`another` 都算上也才 4 份，可怎么数出来是 5 呢？

您回头看 `MakeCallback`。咱们把 `photo` 按值传给形参 `weak`，计数从 4 到了 5。回调又按值捕获了 `weak`，这会儿咱们有 6 份了。等咱们走到断点，形参早就析构了，可咱们在 `photo_finished` 里还留着一份。

您单步执行完切换下载那一句，照片的计数就从 5 减到了 4，`target` 也空了。等咱们调用完 `photo_finished()` 再看，怎么还是 4？因为咱们还没销毁回调对象，您再调用一次都行。

请您记下 `photo.state_` 和 `video.state_` 的值。咱们要看的是它们指向的 `State` 的地址，不用给成员加取地址符 `&`。您再给头文件里的 `delete state;` 打个断点。咱们继续运行到 `window` 所在的右花括号。等程序头一次停在了 `delete` 上，您把形参 `state` 和刚才记下的地址一比，就知道咱们正在释放视频的状态了。

咱们再往下走，`photo_finished` 里的弱指针会把照片的计数减到 3。等 `another` 和 `copy` 也依次析构了，咱们手里就只剩 `photo` 了。等 `photo` 析构了，咱们才第二次停在 `delete` 上。

压缩包呢？咱们进了 `~Window()`，工厂就清掉了窗口地址，可花括号外的 `on_download_finished` 还拿着一份。您在 `main` 最后那句 `on_download_finished();` 后面加一句 `on_download_finished = nullptr;`，咱们重新编译调试。这回您单步走过回调调用，程序还没删掉压缩包的状态。等咱们执行下一句清掉保存的回调，您才会第三次停在 `delete` 上。

要是这个窗口还显示登录状态呢？假如咱们用同一个工厂给下载进度和登录状态的回调发弱指针，您一切换下载，连登录回调也拿不到窗口了。[下篇咱们试试只让下载回调失效](./05-integration.md)。
