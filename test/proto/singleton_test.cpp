#include <aex/proto/singleton/singleton.hpp>
#include <array>
#include <atomic>
#include <gtest/gtest.h>
#include <stdexcept>
#include <thread>

namespace {

TEST(Singleton, ReinitializesAfterReset) {
    using Single = aex::Singleton<int>;
    EXPECT_EQ(Single::init(42), 42);
    EXPECT_EQ(Single::init(7), 42);
    Single::reset();
    Single::reset();
    EXPECT_THROW(static_cast<void>(Single::instance()), std::logic_error);
    EXPECT_EQ(Single::init(7), 7);
    EXPECT_EQ(Single::instance(), 7);
    Single::reset();
}

TEST(Singleton, ConcurrentInitializationConstructsOncePerLifetime) {
    struct Item {
        explicit Item(std::atomic<int>& count) { ++count; }
    };
    using Single = aex::Singleton<Item>;
    std::atomic<int> constructions{0};
    for (int round = 1; round <= 2; ++round) {
        std::array<Item*, 4> results{};
        {
            std::array<std::jthread, 4> workers;
            for (std::size_t i = 0; i < workers.size(); ++i) {
                workers[i] = std::jthread{[&, i] { results[i] = &Single::init(constructions); }};
            }
        }
        EXPECT_EQ(constructions.load(), round);
        for (const auto* result : results) {
            EXPECT_EQ(result, &Single::instance());
        }
        Single::reset();
    }
}

}  // namespace
