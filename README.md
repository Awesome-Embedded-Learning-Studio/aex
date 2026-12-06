# aex

## What's this?

AEX 本身是 AELS 通用的 C++ 基础库，边做边讲。我们期望这里可以是一些C++实践的讲解，更希望做出来的东西有项目在用，做法讲成视频。

## 我是来用库的

那么这里请：

### 构建与测试

你需要一个支持 C++23 的编译器和 CMake，仓里的验证用的是 GCC 和 Clang。在仓根目录依次运行下面的命令，跑完就完成了配置、构建和测试：

```bash
cmake -S . -B build -DAEX_BUILD_TESTS=ON
cmake --build build -j
ctest --test-dir build --output-on-failure
```

## 接入你的项目

aex 的目标都是 CMake 的 INTERFACE 库，只带使用要求、不带源文件，所以接入要做的只是链接目标。你可以安装之后用 `find_package` 找到它，也可以把仓库当子目录加进自己的构建。

### 安装之后用 find_package 接入

`cmake --install` 把头文件和 CMake 配置装到你指定的目录下，`<prefix>` 就是这个安装目录：

```bash
cmake --install build --prefix <prefix>
```

## 我是来看视频的（WIP工程）

视频在 B 站的[《现代 C++ 工程实践》合集](https://space.bilibili.com/294645890/lists/7045956)，UP 主是[“是的一个城管”](https://space.bilibili.com/294645890)。系列讲的是现代 C++ 的工程做法，

## License

aex 以 [MIT License](LICENSE) 发布，可以自由使用、修改和分发，保留版权声明和许可声明即可。
