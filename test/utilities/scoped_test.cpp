#include <aex/utilities/scoped.hpp>
#include <gtest/gtest.h>
#include <type_traits>

namespace {

static_assert(!std::is_copy_constructible_v<aex::Scoped>);
static_assert(!std::is_move_constructible_v<aex::Scoped>);

TEST(Scoped, ExecutesOnceAtScopeExit) {
    int calls = 0;
    {
        const aex::Scoped kGuard{[&] { ++calls; }};
        EXPECT_TRUE(kGuard.is_activate());
        EXPECT_EQ(calls, 0);
    }
    EXPECT_EQ(calls, 1);
}

TEST(Scoped, EarlyRunDisarmsBeforeCallingAndDoesNotRepeat) {
    int calls = 0;
    {
        aex::Scoped guard{[] {}};
        guard.set_action([&] {
            EXPECT_FALSE(guard.is_activate());
            ++calls;
        });
        guard.run();
        guard.run();
        EXPECT_EQ(calls, 1);
    }
    EXPECT_EQ(calls, 1);
}

TEST(Scoped, ReplacementPreservesDisarmedStateUntilReactivated) {
    int calls = 0;
    {
        aex::Scoped cancelled{[&] { ++calls; }};
        cancelled.invalidate();
        aex::Scoped guard{[&] { ++calls; }};
        guard.invalidate();
        guard.set_action([&] { calls += 2; });
        EXPECT_FALSE(guard.is_activate());
        guard.active();
    }
    EXPECT_EQ(calls, 2);
}

}  // namespace
