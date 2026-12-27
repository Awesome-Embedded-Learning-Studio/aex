/**
 * @file control_block.hpp
 * @brief Atomic lifetime tracking for one generation of weak pointers.
 */
#pragma once

#include <aex/memory/allocator.hpp>
#include <aex/runtimes/check.hpp>
#include <atomic>
#include <concepts>
#include <cstdint>
#include <limits>
#include <type_traits>

namespace aex::memory::detail {

/**
 * @brief Packs the factory's live bit and all references into one atomic word.
 *
 * @tparam T Unsigned state word. The factory owns one reference while live.
 * @tparam Alloc Copyable allocator whose copies can release the original storage.
 */
template <std::unsigned_integral T = std::uint32_t, AllocatorBackend Alloc = HostAllocator>
    requires(std::numeric_limits<T>::digits > 1 && std::same_as<T, std::remove_cv_t<T>>)
struct RefBlock {
    static_assert(std::is_nothrow_copy_constructible_v<Alloc>);

    static constexpr T kAliveBit = T{1} << (std::numeric_limits<T>::digits - 1U);

    static constexpr T kCountMask = kAliveBit - T{1};

    /**
     * @brief Starts a live generation with one factory reference.
     * @param[in] alloc Allocator used to obtain this block.
     */
    explicit RefBlock(const Alloc& alloc = Alloc{}) noexcept : allocator_(alloc) {}

    RefBlock(const RefBlock&)            = delete;
    RefBlock& operator=(const RefBlock&) = delete;
    RefBlock(RefBlock&&)                 = delete;
    RefBlock& operator=(RefBlock&&)      = delete;
    ~RefBlock() noexcept                 = default;

    /**
     * @brief Observes the invalidation published by the factory.
     * @return True while this generation remains valid.
     */
    [[nodiscard]] bool is_alive() const noexcept {
        return (state_.load(std::memory_order_acquire) & kAliveBit) != 0;
    }

    /**
     * @brief Reads the count without synchronizing access to the target.
     * @return A snapshot including the factory reference if still live.
     */
    [[nodiscard]] T ref_count() const noexcept {
        return state_.load(std::memory_order_relaxed) & kCountMask;
    }

    /** @brief Retains an existing reference without carrying into the live bit. */
    void add_ref() noexcept {
        // The caller already holds a reference. Only the count needs to change.
        T state = state_.load(std::memory_order_relaxed);
        do {
            safety::Check((state & kCountMask) != kCountMask, "RefBlock reference count overflow");
        } while (!state_.compare_exchange_weak(state, static_cast<T>(state + T{1}),
                                               std::memory_order_relaxed));
    }

    /**
     * @brief Releases one weak reference.
     * @param[in] block Referenced block or nullptr for an empty handle.
     */
    static void release(RefBlock* block) noexcept {
        if (block != nullptr) {
            block->drop(T{1});
        }
    }

    /**
     * @brief Removes the live bit and the factory reference in the same operation.
     * @param[in] block Current generation owned by the factory, or nullptr.
     */
    static void invalidate_and_release(RefBlock* block) noexcept {
        if (block != nullptr) {
            block->drop(kAliveBit | T{1});
        }
    }

private:
    /**
     * @brief Reclaims storage if this operation removes the final reference.
     * @param[in] amount One count, plus the live bit only for the factory.
     */
    void drop(T amount) noexcept {
        // Publish invalidation and acquire prior releases before reclaiming storage.
        const T kPrevious = state_.fetch_sub(amount, std::memory_order_acq_rel);
        safety::DCheck((kPrevious & kCountMask) != 0, "RefBlock reference count underflow");
        safety::DCheck(amount == T{1} || (kPrevious & kAliveBit) != 0, "RefBlock already expired");
        if (kPrevious == amount) {
            // The allocator member becomes inaccessible when the block is destroyed.
            Alloc allocator = allocator_;
            this->~RefBlock();
            allocator.deallocate(this, Layout::of<RefBlock>());
        }
    }

    std::atomic<T>              state_{kAliveBit | T{1}};
    [[no_unique_address]] Alloc allocator_;
};

}  // namespace aex::memory::detail