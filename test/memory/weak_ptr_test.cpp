#include <aex/memory/weak_ptr/factory.hpp>
#include <array>
#include <atomic>
#include <cstdint>
#include <gtest/gtest.h>
#include <thread>
#include <type_traits>
#include <utility>

namespace {

using aex::memory::Allocator;
using aex::memory::Layout;
using aex::memory::WeakPtr;
using aex::memory::WeakPtrFactory;

struct Slot {
    alignas(std::max_align_t) std::array<std::byte, 128> storage{};
    Layout   request{};
    unsigned attempts = 0;
    unsigned releases = 0;
    bool     busy     = false;
};

// Copies share a single slot. Reclamation must use the originating pool.
struct PoolRef {
    Slot& slot;

    [[nodiscard]] void* allocate(Layout layout) noexcept {
        ++slot.attempts;
        if (slot.busy || layout.size > slot.storage.size() ||
            layout.alignment > alignof(std::max_align_t)) {
            return nullptr;
        }
        slot.busy    = true;
        slot.request = layout;
        return slot.storage.data();
    }

    void deallocate(void* ptr, Layout layout) noexcept {
        EXPECT_TRUE(slot.busy);
        EXPECT_EQ(ptr, slot.storage.data());
        EXPECT_EQ(layout, slot.request);
        ++slot.releases;
        slot.busy = false;
    }
};

struct Base {
    int value = 42;
};
struct Derived : virtual Base {};

static_assert(!std::is_copy_constructible_v<WeakPtrFactory<int>>);
static_assert(!std::is_move_constructible_v<WeakPtrFactory<int>>);
static_assert(!std::is_convertible_v<WeakPtr<Base>, WeakPtr<Derived>>);
static_assert(!std::is_convertible_v<WeakPtr<int, PoolRef>, WeakPtr<int>>);
static_assert(std::is_nothrow_move_assignable_v<WeakPtr<int>>);

TEST(WeakPtr, EmptyAndNullHandles) {
    WeakPtr<int> empty;
    EXPECT_EQ(empty, nullptr);
    empty = nullptr;
    EXPECT_FALSE(empty.is_valid());
    EXPECT_EQ(empty.get(), nullptr);
    empty.reset();
}

TEST(WeakPtr, CopiesMovesAndResetsTrackOnlyExternalReferences) {
    int                 owner = 5;
    WeakPtrFactory<int> factory{&owner};
    EXPECT_FALSE(factory.has_weak_ptrs());
    auto first = factory.get_weak_ptr();
    ASSERT_TRUE(first);
    EXPECT_EQ(first.get(), &owner);
    auto         copy = first;
    WeakPtr<int> moved{std::move(first)};
    *moved = 8;
    EXPECT_EQ(*copy, 8);
    const auto& alias = moved;
    moved             = alias;
    EXPECT_EQ(moved.get(), &owner);
    copy = std::move(moved);
    EXPECT_EQ(copy.get(), &owner);
    EXPECT_TRUE(factory.has_weak_ptrs());
    copy = nullptr;
    // Both moved-from handles are still in scope but must retain no references.
    EXPECT_FALSE(factory.has_weak_ptrs());
}

TEST(WeakPtr, InvalidatedGenerationNeverRevives) {
    int                 owner = 42;
    WeakPtrFactory<int> factory{&owner};
    auto                old = factory.get_weak_ptr();
    ASSERT_TRUE(old);
    factory.invalidate_weak_ptrs();
    factory.invalidate_weak_ptrs();
    EXPECT_FALSE(factory.has_weak_ptrs());
    const auto kCurrent = factory.get_weak_ptr();
    EXPECT_EQ(kCurrent.get(), &owner);
    EXPECT_EQ(old, nullptr);
    EXPECT_DEATH({ *old = 0; }, "Invalid WeakPtr");
    old.reset();
    EXPECT_TRUE(factory.has_weak_ptrs());
}

TEST(WeakPtr, ConvertsVirtualBaseOnlyWhileTargetIsLive) {
    WeakPtr<Derived> late;
    WeakPtr<Base>    base;
    {
        Derived                 owner;
        WeakPtrFactory<Derived> factory{&owner};
        late = factory.get_weak_ptr();
        base = late;
        ASSERT_TRUE(base);
        EXPECT_EQ(base.get(), static_cast<Base*>(&owner));
        EXPECT_EQ(base->value, 42);
        const WeakPtr<const Base> kMoved{std::move(base)};
        EXPECT_EQ(kMoved.get(), static_cast<Base*>(&owner));
    }
    EXPECT_FALSE(late);
    base = late;
    EXPECT_EQ(base, nullptr);
    const WeakPtr<Base> kConverted{std::move(late)};
    EXPECT_EQ(kConverted, nullptr);
}

TEST(WeakPtr, PoolExhaustionIsRetryableAndLastHandleReclaimsStorage) {
    Slot                  slot;
    WeakPtr<int, PoolRef> survivor;
    {
        int                          owner = 7;
        WeakPtrFactory<int, PoolRef> factory{&owner, PoolRef{slot}};
        EXPECT_EQ(slot.attempts, 0U);
        auto old = factory.get_weak_ptr();
        survivor = factory.get_weak_ptr();
        ASSERT_EQ(slot.attempts, 1U);
        factory.invalidate_weak_ptrs();
        EXPECT_EQ(slot.attempts, 1U);
        EXPECT_EQ(slot.releases, 0U);
        EXPECT_FALSE(factory.get_weak_ptr());
        EXPECT_FALSE(factory.has_weak_ptrs());
        survivor.reset();
        EXPECT_TRUE(slot.busy);
        old.reset();
        EXPECT_EQ(slot.releases, 1U);
        survivor = factory.get_weak_ptr();
        EXPECT_EQ(survivor.get(), &owner);
    }
    EXPECT_FALSE(survivor);
    EXPECT_TRUE(slot.busy);
    EXPECT_EQ(slot.attempts, 3U);
    survivor.reset();
    EXPECT_EQ(slot.releases, 2U);
    EXPECT_FALSE(slot.busy);
}

TEST(WeakPtr, FactoryReclaimsOnlyItsOwnPoolAfterAssignment) {
    Slot first;
    Slot second;
    int  owner = 1;
    {
        WeakPtrFactory<int, PoolRef> a{&owner, PoolRef{first}};
        WeakPtrFactory<int, PoolRef> b{&owner, PoolRef{second}};
        auto                         left   = a.get_weak_ptr();
        const auto                   kRight = b.get_weak_ptr();
        a.invalidate_weak_ptrs();
        left = kRight;
        EXPECT_EQ(first.releases, 1U);
        EXPECT_EQ(second.releases, 0U);
        EXPECT_EQ(left.get(), &owner);
    }
    EXPECT_EQ(second.releases, 1U);
    EXPECT_EQ(second.attempts, 1U);
}

TEST(WeakPtr, NullBackendCannotIssueAHandle) {
    int                            owner = 1;
    WeakPtrFactory<int, Allocator> factory{&owner, aex::memory::NullAllocator()};
    EXPECT_FALSE(factory.get_weak_ptr());
    EXPECT_FALSE(factory.has_weak_ptrs());
}

TEST(WeakPtr, SmallCounterCannotCarryIntoLiveBit) {
    using SmallBlock = aex::memory::detail::RefBlock<std::uint8_t>;
    SmallBlock block;
    for (unsigned count = 1; count < SmallBlock::kCountMask; ++count) {
        block.add_ref();
    }
    EXPECT_TRUE(block.is_alive());
    EXPECT_EQ(block.ref_count(), 127U);
    EXPECT_DEATH(block.add_ref(), "reference count overflow");
}

TEST(WeakPtr, DistinctHandlesCanReleaseDuringInvalidation) {
    Slot                         slot;
    int                          owner = 42;
    WeakPtrFactory<int, PoolRef> factory{&owner, PoolRef{slot}};
    auto                         weak = factory.get_weak_ptr();
    ASSERT_TRUE(weak);
    std::atomic<bool> start{false};
    std::thread       worker{[copy = weak, &start] mutable {
        start.wait(false);
        for (int i = 0; i < 1000; ++i) {
            auto local = copy;
            local.reset();
        }
        copy.reset();
    }};
    start.store(true);
    start.notify_one();
    weak.reset();
    factory.invalidate_weak_ptrs();
    worker.join();
    EXPECT_EQ(slot.releases, 1U);
    EXPECT_FALSE(slot.busy);
}

}  // namespace
