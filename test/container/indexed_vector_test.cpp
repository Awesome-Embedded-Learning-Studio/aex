#include <aex/container/indexed_vector.hpp>
#include <any>
#include <gtest/gtest.h>
#include <stdexcept>
#include <utility>

namespace {

TEST(IndexedVector, RejectsInvalidCursorWithoutChangingSelection) {
    aex::indexed_vector<int> items;
    EXPECT_THROW(items.at_cursor(), std::out_of_range);
    EXPECT_THROW(items.next(), std::out_of_range);
    items.push_back(5);
    EXPECT_THROW(items.set_cursor(1), std::out_of_range);
    EXPECT_THROW(items.prev(), std::out_of_range);
    EXPECT_EQ(items.at_cursor(), 5);
}

TEST(IndexedVector, FirstInsertionSelectsZeroAndLaterInsertionsKeepSelection) {
    aex::indexed_vector<int> items;
    items.insert(items.begin(), 5);
    EXPECT_EQ(items.cursor(), 0U);
    items.insert(items.begin(), {1, 2});
    EXPECT_EQ(items.cursor(), 2U);
    EXPECT_EQ(items.at_cursor(), 5);
    items.set_mode(aex::IndexingMode::Recycled);
    items.next();
    EXPECT_EQ(items.at_cursor(), 1);
    items.prev();
    EXPECT_EQ(items.at_cursor(), 5);
    items.clear();
    items.emplace(items.end(), 7);
    EXPECT_EQ(items.at_cursor(), 7);
}

TEST(IndexedVector, MovedFromContainerAcceptsANewFirstElement) {
    aex::indexed_vector<int> source{1, 2, 3};
    source.set_cursor(2);
    auto moved = std::move(source);
    EXPECT_EQ(moved.at_cursor(), 3);
    // Reuse without clear() checks the documented postcondition of both moves.
    source.push_back(4);
    EXPECT_EQ(source.at_cursor(), 4);
    source = std::move(moved);
    EXPECT_EQ(source.at_cursor(), 3);
    moved.insert(moved.begin(), 5);
    EXPECT_EQ(moved.at_cursor(), 5);
}

TEST(IndexedVector, MoveAssignmentDoesNotWrapTheWholeVectorInOneElement) {
    aex::indexed_vector<std::any> source{1, 2, 3};
    source.set_cursor(2);
    aex::indexed_vector<std::any> destination;
    destination = std::move(source);
    ASSERT_EQ(destination.size(), 3U);
    EXPECT_EQ(destination.cursor(), 2U);
    EXPECT_EQ(std::any_cast<int>(destination.at_cursor()), 3);
}

template <typename T>
concept HasData = requires(T& items) { items.data(); };
static_assert(HasData<aex::indexed_vector<int>>);
static_assert(!HasData<aex::indexed_vector<bool>>);

TEST(IndexedVector, BooleanCursorUsesVectorProxyAndConstValue) {
    aex::indexed_vector<bool> flags{false, true};
    flags.at_cursor() = true;
    EXPECT_TRUE(std::as_const(flags).at_cursor());
    flags.next();
    flags.at_cursor() = false;
    EXPECT_FALSE(std::as_const(flags).at_cursor());
}

}  // namespace
