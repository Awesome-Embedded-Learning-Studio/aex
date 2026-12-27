#include <aex/container/keymap.hpp>
#include <array>
#include <cstddef>
#include <cstdint>
#include <gtest/gtest.h>
#include <optional>
#include <string_view>
#include <type_traits>
#include <utility>

namespace {

using aex::container::KeyMap;

enum class Arrow : std::uint8_t {
    kUp,
    kDown,
    kLeft,
    kRight,
};

constexpr KeyMap kArrows{
    std::pair{103U, Arrow::kUp},
    std::pair{108U, Arrow::kDown},
    std::pair{105U, Arrow::kLeft},
    std::pair{106U, Arrow::kRight},
};

static_assert(kArrows.size() == 4);
static_assert(noexcept(kArrows.find(103U)));
static_assert(kArrows.find(103U) == Arrow::kUp);
static_assert(kArrows.find(108U) == Arrow::kDown);
static_assert(!kArrows.find(107U));

constexpr KeyMap<int, int, 0> kEmpty{};
static_assert(kEmpty.size() == 0 && !kEmpty.find(0));
constexpr KeyMap kSingle{std::pair{7, 0}};
static_assert(kSingle.find(7) == 0 && !kSingle.find(8));

// Requiring a constant expression tests construction without breaking the test build.
template <int... Keys>
concept ValidKeys = requires {
    typename std::integral_constant<std::size_t, KeyMap{std::pair{Keys, 0}...}.size()>;
};

static_assert(ValidKeys<3, 1, 2>);
static_assert(!ValidKeys<3, 1, 3>);

TEST(KeyMap, PreservesPairsWhenSortingByKey) {
    EXPECT_EQ(kArrows.find(103U), Arrow::kUp);
    EXPECT_EQ(kArrows.find(105U), Arrow::kLeft);
    EXPECT_EQ(kArrows.find(106U), Arrow::kRight);
    EXPECT_EQ(kArrows.find(108U), Arrow::kDown);
}

TEST(KeyMap, RejectsKeysBeforeBetweenAndAfterEntries) {
    for (const unsigned kCode : {102U, 104U, 107U, 109U}) {
        EXPECT_EQ(kArrows.find(kCode), std::nullopt);
    }
}

TEST(KeyMap, AcceptsAnArrayAndRepeatedValues) {
    using namespace std::string_view_literals;
    constexpr KeyMap kNames{std::array{
        std::pair{"up"sv, Arrow::kUp},
        std::pair{"down"sv, Arrow::kDown},
        std::pair{"north"sv, Arrow::kUp},
    }};
    EXPECT_EQ(kNames.find("north"), Arrow::kUp);
    EXPECT_EQ(kNames.find("up"), Arrow::kUp);
    EXPECT_EQ(kNames.find("no"), std::nullopt);
}

}  // namespace
