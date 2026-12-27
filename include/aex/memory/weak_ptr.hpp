/**
 * @file weak_ptr.hpp
 * @brief Non-owning references to objects managed outside shared ownership.
 */
#pragma once

#include <aex/memory/weak_ptr/control_block.hpp>
#include <aex/runtimes/check.hpp>
#include <cstddef>
#include <cstdint>
#include <type_traits>
#include <utility>

namespace aex::memory {

template <typename T, AllocatorBackend Alloc = HostAllocator>
class WeakPtrFactory;

/**
 * @brief Observes an object without extending its lifetime.
 *
 * Check, convert and dereference on the owner's sequence, serialized with
 * invalidation and destruction. A successful check does not pin the object.
 * Distinct handles can be copied and released on other threads if the storage
 * backend supports final release there. Never race a mutation of the same handle.
 *
 * @tparam T Observed object type.
 * @tparam Alloc Control block allocator shared with the issuing factory.
 */
template <typename T, AllocatorBackend Alloc = HostAllocator>
class WeakPtr {
    using Block = detail::RefBlock<std::uint32_t, Alloc>;
    friend class WeakPtrFactory<T, Alloc>;
    template <typename, AllocatorBackend>
    friend class WeakPtr;

public:
    /** @brief Constructs an empty weak pointer. */
    constexpr WeakPtr() noexcept = default;
    /** @brief Allows assignment and initialization from nullptr. */
    explicit(false) constexpr WeakPtr(std::nullptr_t) noexcept {}

    /**
     * @brief Shares the control block without retaining the owner.
     * @param[in] other Source handle.
     */
    WeakPtr(const WeakPtr& other) noexcept : WeakPtr(other.ptr_, other.block_) {}

    /**
     * @brief Transfers a reference and clears the source.
     * @param[in,out] other Source handle.
     */
    WeakPtr(WeakPtr&& other) noexcept
        : ptr_(std::exchange(other.ptr_, nullptr)), block_(std::exchange(other.block_, nullptr)) {}

    /**
     * @brief Converts only a live target, since virtual base adjustment can read the object.
     * @tparam U Source object type.
     * @param[in] other Handle with a compatible pointer and allocator type.
     */
    template <typename U>
        requires std::is_convertible_v<U*, T*>
    explicit(false) WeakPtr(const WeakPtr<U, Alloc>& other) noexcept
        : WeakPtr(other.get(), other.block_) {}

    /**
     * @brief Transfers a convertible reference without changing its count.
     * @tparam U Source object type.
     * @param[in,out] other Source handle, emptied on return.
     */
    template <typename U>
        requires std::is_convertible_v<U*, T*>
    explicit(false) WeakPtr(WeakPtr<U, Alloc>&& other) noexcept
        : ptr_(other.get()), block_(std::exchange(other.block_, nullptr)) {
        other.ptr_ = nullptr;
    }

    /** @brief Releases this handle's reference to the control block. */
    ~WeakPtr() noexcept { Block::release(block_); }

    /**
     * @brief Takes a copy or a moved handle and releases the previous reference.
     * @param[in] other Replacement handle.
     * @return This handle.
     */
    WeakPtr& operator=(WeakPtr other) noexcept {
        std::swap(ptr_, other.ptr_);
        std::swap(block_, other.block_);
        return *this;
    }

    /** @brief Releases this reference without invalidating other handles. */
    void reset() noexcept { *this = nullptr; }

    /**
     * @brief Checks the generation before exposing the borrowed pointer.
     * @return The live target or nullptr.
     */
    [[nodiscard]] T* get() const noexcept {
        return block_ != nullptr && block_->is_alive() ? ptr_ : nullptr;
    }

    /**
     * @brief Checks this reference.
     * @return True if the target is accessible.
     */
    [[nodiscard]] bool is_valid() const noexcept { return get() != nullptr; }

    /**
     * @brief Tests validity in a boolean context.
     * @return True if the target is accessible.
     */
    [[nodiscard]] explicit operator bool() const noexcept { return is_valid(); }

    /**
     * @brief Compares with nullptr.
     * @return True for empty or invalidated handles.
     */
    [[nodiscard]] bool operator==(std::nullptr_t) const noexcept { return !is_valid(); }

    /**
     * @brief Checks the target even in release builds.
     * @return The live target, or reports an assertion failure.
     */
    T* operator->() const noexcept {
        auto* ptr = get();
        safety::Check(ptr != nullptr, "Invalid WeakPtr");
        return ptr;
    }

    /**
     * @brief Accesses the checked target.
     * @return A borrowed reference to the live object.
     */
    T& operator*() const noexcept { return *operator->(); }

private:
    WeakPtr(T* ptr, Block* block) noexcept : ptr_(ptr), block_(block) {
        if (block_ != nullptr) {
            block_->add_ref();
        }
    }

    T*     ptr_   = nullptr;
    Block* block_ = nullptr;
};

}  // namespace aex::memory
