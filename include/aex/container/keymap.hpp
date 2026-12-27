/**
 * @file keymap.hpp
 * @brief Fixed key-to-value mappings built at compile time.
 */
#pragma once

#include <algorithm>
#include <array>
#include <concepts>
#include <cstddef>
#include <functional>
#include <optional>
#include <type_traits>
#include <utility>

namespace aex::container {

/**
 * @brief Stores a sorted table inline and looks up keys by binary search.
 *
 * Keys must have a strict weak ordering under std::less<>. Two keys are
 * equivalent if neither precedes the other. Values need not be ordered.
 *
 * @tparam Key Lookup key type.
 * @tparam Value Mapped type copied on a successful lookup.
 * @tparam Size Number of entries in the table.
 */
template <typename Key, typename Value, std::size_t Size>
class KeyMap {
    using Entry = std::pair<Key, Value>;
    static constexpr std::less<> kLess{};

public:
    /**
     * @brief Sorts the entries at compile time and rejects duplicate keys.
     * @param[in] entries Key-value pairs in any order.
     */
    consteval explicit KeyMap(std::array<Entry, Size> entries) : entries_(std::move(entries)) {
        std::ranges::sort(entries_, kLess, &Entry::first);
        for (std::size_t i = 1; i < Size; ++i) {
            if (!kLess(entries_[i - 1].first, entries_[i].first)) {
                duplicate_key();
            }
        }
    }

    /**
     * @brief Builds a table directly from pairs of the same type.
     * @param[in] entries One pair per key.
     */
    consteval explicit KeyMap(std::same_as<Entry> auto... entries)
        requires(sizeof...(entries) == Size)
        : KeyMap(std::array<Entry, Size>{std::move(entries)...}) {}

    /**
     * @brief Looks up a key at compile time or at runtime.
     * @param[in] key Key to search for.
     * @return A copy of the mapped value, or std::nullopt if the key is absent.
     */
    [[nodiscard]] constexpr std::optional<Value> find(const Key& key) const
        noexcept(std::is_nothrow_invocable_r_v<bool, std::less<>, const Key&, const Key&> &&
                 std::is_nothrow_copy_constructible_v<Value>) {
        const auto kIt = std::ranges::lower_bound(entries_, key, kLess, &Entry::first);
        if (kIt == entries_.end() || kLess(key, kIt->first)) {
            return std::nullopt;
        }
        return kIt->second;
    }

    /** @brief Returns the number of key-value pairs. */
    [[nodiscard]] constexpr std::size_t size() const noexcept { return entries_.size(); }

private:
    // Calling a non-constexpr function from the consteval constructor fails compilation.
    static void duplicate_key() noexcept {}

    std::array<Entry, Size> entries_;
};

/** @brief Deduces the key, value and table size from a nonempty list of pairs. */
template <typename Key, typename Value, typename... Rest>
KeyMap(std::pair<Key, Value>, Rest...) -> KeyMap<Key, Value, 1 + sizeof...(Rest)>;

}  // namespace aex::container
