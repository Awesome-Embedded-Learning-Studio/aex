/**
 * @file factory.hpp
 * @brief Creates and invalidates weak references to an externally owned object.
 */
#pragma once

#include <aex/memory/weak_ptr.hpp>
#include <new>
#include <utility>

namespace aex::memory {

/**
 * @brief Issues weak pointers on the owner's sequence.
 *
 * Declare the factory last so it invalidates references before other members
 * are destroyed. Invalidate explicitly before running any reentrant teardown.
 * All factory operations must be serialized with access to the owner.
 *
 * @tparam T Object at a stable address for the lifetime of the factory.
 * @tparam Alloc Allocator whose copies can free each other's allocations.
 */
template <typename T, AllocatorBackend Alloc>
class WeakPtrFactory {
    using Block = detail::RefBlock<std::uint32_t, Alloc>;

public:
    /**
     * @brief Binds the owner without allocating a control block.
     * @param[in] owner Non-null observed object.
     * @param[in] alloc Storage backend. Its resources must outlive all issued handles.
     */
    explicit WeakPtrFactory(T* owner, const Alloc& alloc = Alloc{}) noexcept
        : owner_(owner), allocator_(alloc) {
        safety::Check(owner_ != nullptr, "WeakPtrFactory requires a non-null owner");
    }

    WeakPtrFactory(const WeakPtrFactory&)            = delete;
    WeakPtrFactory& operator=(const WeakPtrFactory&) = delete;
    WeakPtrFactory(WeakPtrFactory&&)                 = delete;
    WeakPtrFactory& operator=(WeakPtrFactory&&)      = delete;

    /** @brief Invalidates the current generation without allocating a replacement. */
    ~WeakPtrFactory() noexcept { invalidate_weak_ptrs(); }

    /**
     * @brief Allocates the generation on first use, retrying after allocation failure.
     * @return A reference to the owner or an empty handle if allocation failed.
     */
    [[nodiscard]] WeakPtr<T, Alloc> get_weak_ptr() noexcept {
        if (block_ == nullptr) {
            void* storage = allocator_.allocate(Layout::of<Block>());
            if (storage == nullptr) {
                return {};
            }
            block_ = ::new (storage) Block{allocator_};
        }
        return WeakPtr<T, Alloc>{owner_, block_};
    }

    /** @brief Expires this generation. Later requests start a new generation. */
    void invalidate_weak_ptrs() noexcept {
        Block::invalidate_and_release(std::exchange(block_, nullptr));
    }

    /**
     * @brief Takes a snapshot of the current generation's references.
     * @return True if the factory shares its block with at least one weak pointer.
     */
    [[nodiscard]] bool has_weak_ptrs() const noexcept {
        return block_ != nullptr && block_->ref_count() > 1U;
    }

private:
    T*                          owner_;
    Block*                      block_ = nullptr;
    [[no_unique_address]] Alloc allocator_;
};

}  // namespace aex::memory
