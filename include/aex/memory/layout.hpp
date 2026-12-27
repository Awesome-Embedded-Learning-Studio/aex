/**
 * @file layout.hpp
 * @author CharlieChen114514 (725610365@qq.com)
 * @brief Memory allocation layout descriptor carrying size and alignment.
 * @version 0.1
 * @date 2026-12-13
 *
 * @copyright Copyright (c) 2026
 *
 */
#pragma once

#include <cstddef>

namespace aex::memory {

/**
 * @brief Describes the size and alignment of a memory allocation request.
 *
 * @since 0.2.0
 */
struct Layout {
    std::size_t size      = 0;
    std::size_t alignment = alignof(std::max_align_t);

    /**
     * @brief Checks whether the alignment is a non-zero power of two.
     *
     * @return true when alignment is a valid power of two, false otherwise.
     */
    [[nodiscard]] constexpr bool is_valid() const noexcept {
        return alignment != 0 && (alignment & (alignment - 1)) == 0;
    }

    /**
     * @brief Builds the layout matching a single object of type T.
     *
     * @tparam T Object type to describe.
     * @return Layout carrying sizeof(T) and alignof(T).
     */
    template <typename T>
    [[nodiscard]] static constexpr Layout of() noexcept {
        return Layout{.size = sizeof(T), .alignment = alignof(T)};
    }

    /**
     * @brief Compares two layouts for identical size and alignment.
     *
     * @param[in] other Other layout to compare against.
     * @return true when size and alignment are both equal.
     */
    [[nodiscard]] constexpr bool operator==(const Layout& other) const noexcept = default;
};

}  // namespace aex::memory
