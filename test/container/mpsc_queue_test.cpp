#include <aex/container/mpsc_queue.hpp>
#include <array>
#include <cstddef>
#include <gtest/gtest.h>
#include <thread>
#include <utility>

namespace {

template <std::size_t Capacity>
concept ValidQueue = requires { typename aex::lockfree::MpscQueue<int, Capacity>; };

static_assert(!ValidQueue<0> && !ValidQueue<1> && !ValidQueue<3>);
static_assert(ValidQueue<2> && ValidQueue<4>);

TEST(MpscQueue, ReusesBothSlotsAfterWraparound) {
    aex::lockfree::MpscQueue<int, 2> queue;
    EXPECT_TRUE(queue.try_push(1));
    EXPECT_TRUE(queue.try_push(2));
    int value = 0;
    ASSERT_TRUE(queue.try_pop(value));
    EXPECT_EQ(value, 1);
    EXPECT_TRUE(queue.try_push(3));
    std::array<int, 2> out{};
    EXPECT_EQ(queue.try_pop_batch(out.data(), out.size()), 2U);
    EXPECT_EQ(out[0], 2);
    EXPECT_EQ(out[1], 3);
    EXPECT_TRUE(queue.empty());
}

TEST(MpscQueue, DestroysRemainingElementsWithoutDefaultConstruction) {
    struct Item {
        explicit Item(int& releases) : counter(&releases) {}
        Item(Item&& other) noexcept : counter(std::exchange(other.counter, nullptr)) {}
        ~Item() {
            if (counter != nullptr) {
                ++*counter;
            }
        }
        int* counter;
    };
    int releases = 0;
    {
        aex::lockfree::MpscQueue<Item, 2> queue;
        queue.try_push(Item{releases});
        EXPECT_EQ(releases, 0);
    }
    EXPECT_EQ(releases, 1);
}

TEST(MpscQueue, ConcurrentProducersPreserveEachStream) {
    constexpr int                    kItems = 1024;
    aex::lockfree::MpscQueue<int, 8> queue;
    const auto                       kProduce = [&](int id) {
        for (int i = 0; i < kItems; ++i) {
            queue.try_push((2 * i) + id);
        }
    };
    const std::jthread kFirst{kProduce, 0};
    const std::jthread kSecond{kProduce, 1};
    std::array<int, 2> next{};
    for (int i = 0; i < 2 * kItems; ++i) {
        int value = 0;
        while (!queue.try_pop(value)) {
            std::this_thread::yield();
        }
        const auto kId = static_cast<std::size_t>(value) % 2U;
        EXPECT_EQ(value / 2, next[kId]);
        ++next[kId];
    }
    EXPECT_EQ(next[0], kItems);
    EXPECT_EQ(next[1], kItems);
}

}  // namespace
