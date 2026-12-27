#include <aex/memory/allocator.hpp>
#include <array>
#include <cstddef>
#include <cstdint>
#include <gtest/gtest.h>
#include <new>

namespace {

struct alignas(64) OverAlignedBlock {
    std::uint64_t payload[4] = {1, 2, 3, 4};
};

class FixedSlotBackend {
public:
    [[nodiscard]] void* allocate(aex::memory::Layout layout) noexcept {
        ++allocate_calls_;
        last_allocate_layout_ = layout;
        if (in_use_ || layout.size > storage_.size() || layout.alignment > 64U) {
            return nullptr;
        }
        in_use_ = true;
        return storage_.data();
    }

    void deallocate(void* ptr, aex::memory::Layout layout) noexcept {
        ++deallocate_calls_;
        last_deallocate_layout_ = layout;
        if (ptr == storage_.data()) {
            in_use_ = false;
        }
    }

    [[nodiscard]] std::size_t allocate_calls() const noexcept { return allocate_calls_; }
    [[nodiscard]] std::size_t deallocate_calls() const noexcept { return deallocate_calls_; }
    [[nodiscard]] bool        in_use() const noexcept { return in_use_; }
    [[nodiscard]] aex::memory::Layout last_allocate_layout() const noexcept {
        return last_allocate_layout_;
    }
    [[nodiscard]] aex::memory::Layout last_deallocate_layout() const noexcept {
        return last_deallocate_layout_;
    }

private:
    alignas(64) std::array<std::byte, 128> storage_{};
    bool                in_use_                 = false;
    std::size_t         allocate_calls_         = 0;
    std::size_t         deallocate_calls_       = 0;
    aex::memory::Layout last_allocate_layout_   = {};
    aex::memory::Layout last_deallocate_layout_ = {};
};

static_assert(aex::memory::AllocatorBackend<FixedSlotBackend>);

class SampleOwner {
public:
    explicit SampleOwner(aex::memory::Allocator allocator = {}) noexcept : allocator_(allocator) {}

    [[nodiscard]] aex::memory::Allocator allocator() const noexcept { return allocator_; }

private:
    aex::memory::Allocator allocator_;
};

TEST(Allocator, DefaultConstructedUsesHostBindings) {
    const aex::memory::Allocator kDefaultAlloc;
    EXPECT_TRUE(static_cast<bool>(kDefaultAlloc));
    EXPECT_EQ(kDefaultAlloc, aex::memory::DefaultAllocator());

    const auto kLayout = aex::memory::Layout::of<OverAlignedBlock>();
    void*      storage = kDefaultAlloc.allocate(kLayout);
    ASSERT_NE(storage, nullptr);
    EXPECT_EQ(reinterpret_cast<std::uintptr_t>(storage) % kLayout.alignment, 0U);

    auto* block = ::new (storage) OverAlignedBlock{};
    EXPECT_EQ(block->payload[0], 1U);
    EXPECT_EQ(block->payload[3], 4U);
    block->~OverAlignedBlock();

    kDefaultAlloc.deallocate(storage, kLayout);
}

TEST(Allocator, RejectsInvalidOrZeroSizedRequests) {
    const aex::memory::Allocator kDefaultAlloc;
    EXPECT_EQ(kDefaultAlloc.allocate(aex::memory::Layout{.size = 0, .alignment = 8}), nullptr);
    EXPECT_EQ(kDefaultAlloc.allocate(aex::memory::Layout{.size = 16, .alignment = 0}), nullptr);
    EXPECT_EQ(kDefaultAlloc.allocate(aex::memory::Layout{.size = 16, .alignment = 3}), nullptr);

    kDefaultAlloc.deallocate(nullptr, aex::memory::Layout{.size = 16, .alignment = 8});
}

TEST(Allocator, NullAllocatorAlwaysReturnsNull) {
    const auto kNullAlloc = aex::memory::NullAllocator();
    EXPECT_FALSE(static_cast<bool>(kNullAlloc));
    EXPECT_NE(kNullAlloc, aex::memory::DefaultAllocator());
    EXPECT_EQ(kNullAlloc.allocate(aex::memory::Layout::of<std::uint64_t>()), nullptr);
    kNullAlloc.deallocate(nullptr, aex::memory::Layout::of<std::uint64_t>());
}

TEST(Allocator, CustomBackendOverridesDefault) {
    FixedSlotBackend backend;
    const auto       kPoolAlloc = aex::memory::Allocator::from(backend);
    EXPECT_TRUE(static_cast<bool>(kPoolAlloc));
    EXPECT_NE(kPoolAlloc, aex::memory::DefaultAllocator());

    const SampleOwner kDefaultOwner;
    const SampleOwner kPoolOwner{kPoolAlloc};
    const SampleOwner kNullOwner{aex::memory::NullAllocator()};
    EXPECT_EQ(kDefaultOwner.allocator(), aex::memory::DefaultAllocator());
    EXPECT_EQ(kPoolOwner.allocator(), kPoolAlloc);
    EXPECT_EQ(kNullOwner.allocator(), aex::memory::NullAllocator());

    const auto kLayout = aex::memory::Layout::of<OverAlignedBlock>();
    void*      first   = kPoolAlloc.allocate(kLayout);
    ASSERT_NE(first, nullptr);
    EXPECT_TRUE(backend.in_use());
    EXPECT_EQ(backend.allocate_calls(), 1U);
    EXPECT_EQ(backend.last_allocate_layout(), kLayout);

    // Exhausted pool returns nullptr without throwing.
    EXPECT_EQ(kPoolAlloc.allocate(kLayout), nullptr);
    EXPECT_EQ(backend.allocate_calls(), 2U);

    // Passing nullptr to deallocate does not invoke the backend.
    kPoolAlloc.deallocate(nullptr, kLayout);
    EXPECT_EQ(backend.deallocate_calls(), 0U);

    kPoolAlloc.deallocate(first, kLayout);
    EXPECT_FALSE(backend.in_use());
    EXPECT_EQ(backend.deallocate_calls(), 1U);
    EXPECT_EQ(backend.last_deallocate_layout(), kLayout);
}

}  // namespace
