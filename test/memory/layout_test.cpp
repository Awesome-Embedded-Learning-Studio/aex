#include <aex/memory/layout.hpp>
#include <cstdint>
#include <gtest/gtest.h>

namespace {

struct alignas(64) OverAlignedRecord {
    std::uint64_t value = 0;
};

static_assert(aex::memory::Layout{.size = 16, .alignment = 8}.is_valid());
static_assert(aex::memory::Layout{.size = 0, .alignment = 1}.is_valid());
static_assert(!aex::memory::Layout{.size = 16, .alignment = 0}.is_valid());
static_assert(!aex::memory::Layout{.size = 16, .alignment = 3}.is_valid());
static_assert(!aex::memory::Layout{.size = 16, .alignment = 12}.is_valid());

static_assert(aex::memory::Layout::of<std::uint32_t>() == aex::memory::Layout{
                                                              .size      = sizeof(std::uint32_t),
                                                              .alignment = alignof(std::uint32_t),
                                                          });
static_assert(aex::memory::Layout::of<OverAlignedRecord>().alignment == 64);

TEST(Layout, ValidatesPowerOfTwoAlignments) {
    EXPECT_TRUE((aex::memory::Layout{.size = 8, .alignment = 1}.is_valid()));
    EXPECT_TRUE((aex::memory::Layout{.size = 8, .alignment = 16}.is_valid()));
    EXPECT_TRUE((aex::memory::Layout{.size = 8, .alignment = 64}.is_valid()));

    EXPECT_FALSE((aex::memory::Layout{.size = 8, .alignment = 0}.is_valid()));
    EXPECT_FALSE((aex::memory::Layout{.size = 8, .alignment = 6}.is_valid()));
    EXPECT_FALSE((aex::memory::Layout{.size = 8, .alignment = 24}.is_valid()));
}

TEST(Layout, ComputesTypeLayout) {
    const auto kLayout = aex::memory::Layout::of<OverAlignedRecord>();
    EXPECT_EQ(kLayout.size, sizeof(OverAlignedRecord));
    EXPECT_EQ(kLayout.alignment, 64U);
    EXPECT_TRUE(kLayout.is_valid());
}

}  // namespace
