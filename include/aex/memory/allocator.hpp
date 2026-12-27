/**
 * @file allocator.hpp
 * @author CharlieChen114514 (725610365@qq.com)
 * @brief Non-owning memory allocator handle defaulting to platform host bindings.
 * @version 0.1
 * @date 2026-12-13
 *
 * @copyright Copyright (c) 2026
 *
 */
#pragma once

#include <aex/hosts/host_bindings.hpp>
#include <aex/memory/layout.hpp>
#include <concepts>
#include <cstddef>

namespace aex::memory {

/**
 * @brief Explicit function table backing an Allocator handle.
 *
 * Using an explicit table avoids virtual destructors and pure-virtual runtime
 * helpers so allocator handles stay usable in freestanding targets without a
 * global operator delete or __cxa_pure_virtual.
 *
 * @since 0.2.0
 */
struct AllocatorVTable {
    void* (*allocate)(void* context, Layout layout) noexcept             = nullptr;
    void (*deallocate)(void* context, void* ptr, Layout layout) noexcept = nullptr;
};

/**
 * @brief Constrains custom allocator backends adapted by Allocator::from.
 *
 * @tparam Backend Concrete allocator or pool type.
 * @since 0.2.0
 */
template <typename Backend>
concept AllocatorBackend = requires(Backend& backend, void* ptr, Layout layout) {
    { backend.allocate(layout) } noexcept -> std::same_as<void*>;
    { backend.deallocate(ptr, layout) } noexcept -> std::same_as<void>;
};

/**
 * @brief Non-owning value handle to a memory allocator backend.
 *
 * Default construction binds to the platform default allocation hooks declared
 * in aex/hosts/host_bindings.hpp (aex::host::Allocate and aex::host::Deallocate).
 * Targets that require custom storage (such as static pools) or forbid heap use
 * can explicitly construct a handle via Allocator::from or NullAllocator without
 * introducing link-time references to the host allocation hooks.
 *
 * @since 0.2.0
 */
class Allocator {
public:
    /**
     * @brief Constructs an allocator handle bound to the platform host bindings.
     *
     * Calling this constructor introduces link-time references to
     * aex::host::Allocate and aex::host::Deallocate.
     */
    constexpr Allocator() noexcept : vtable_(default_host_vtable()) {}

    /**
     * @brief Constructs a handle from an explicit context pointer and vtable.
     *
     * @param[in] context Opaque backend pointer forwarded to vtable entries.
     * @param[in] vtable Function table describing allocation operations.
     */
    constexpr Allocator(void* context, const AllocatorVTable* vtable) noexcept
        : context_(context), vtable_(vtable) {}

    /**
     * @brief Adapts a concrete backend instance into an Allocator handle.
     *
     * Does not reference aex::host::Allocate or aex::host::Deallocate.
     *
     * @tparam Backend Concrete backend satisfying AllocatorBackend.
     * @param[in] backend Backend instance that must outlive issued allocations.
     * @return Non-owning Allocator handle bound to backend.
     */
    template <AllocatorBackend Backend>
    [[nodiscard]] static constexpr Allocator from(Backend& backend) noexcept {
        static constexpr AllocatorVTable kVTable{
            +[](void* ctx, Layout layout) noexcept -> void* {
                return static_cast<Backend*>(ctx)->allocate(layout);
            },
            +[](void* ctx, void* ptr, Layout layout) noexcept {
                static_cast<Backend*>(ctx)->deallocate(ptr, layout);
            },
        };
        return Allocator{&backend, &kVTable};
    }

    /**
     * @brief Allocates uninitialized storage matching layout.
     *
     * @param[in] layout Requested byte size and power-of-two alignment.
     * @return Pointer to allocated storage, or nullptr on invalid layout or failure.
     */
    [[nodiscard]] void* allocate(Layout layout) const noexcept {
        if (vtable_ == nullptr || vtable_->allocate == nullptr || !layout.is_valid() ||
            layout.size == 0) {
            return nullptr;
        }
        return vtable_->allocate(context_, layout);
    }

    /**
     * @brief Returns storage previously obtained from allocate.
     *
     * Passing nullptr or an invalid layout is a no-op.
     *
     * @param[in] ptr Pointer returned by allocate, or nullptr.
     * @param[in] layout Original layout passed to allocate.
     */
    void deallocate(void* ptr, Layout layout) const noexcept {
        if (ptr == nullptr || vtable_ == nullptr || vtable_->deallocate == nullptr ||
            !layout.is_valid() || layout.size == 0) {
            return;
        }
        vtable_->deallocate(context_, ptr, layout);
    }

    /**
     * @brief Reports whether the handle binds valid allocate and deallocate entries.
     *
     * @return true when both function pointers are present, false otherwise.
     */
    [[nodiscard]] constexpr explicit operator bool() const noexcept {
        return vtable_ != nullptr && vtable_->allocate != nullptr && vtable_->deallocate != nullptr;
    }

    /**
     * @brief Compares two allocator handles for identical context and vtable bindings.
     *
     * @param[in] other Other allocator handle.
     * @return true when both handles reference the same context and vtable.
     */
    [[nodiscard]] constexpr bool operator==(const Allocator& other) const noexcept = default;

private:
    static constexpr const AllocatorVTable* default_host_vtable() noexcept {
        static constexpr AllocatorVTable kHostVTable{
            .allocate = +[](void* /*context*/, Layout layout) noexcept -> void* {
                return host::Allocate(layout);
            },
            .deallocate = +[](void* /*context*/, void* ptr,
                              Layout layout) noexcept { host::Deallocate(ptr, layout); },
        };
        return &kHostVTable;
    }

    void*                  context_ = nullptr;
    const AllocatorVTable* vtable_  = nullptr;
};

/**
 * @brief Returns an empty allocator handle that always fails allocation.
 *
 * Does not reference aex::host::Allocate or aex::host::Deallocate.
 *
 * @return Empty Allocator handle.
 * @since 0.2.0
 */
[[nodiscard]] constexpr Allocator NullAllocator() noexcept {
    return Allocator{nullptr, nullptr};
}

/**
 * @brief Returns an allocator handle bound to the platform host bindings.
 *
 * Equivalent to default-constructing Allocator.
 *
 * @return Allocator handle forwarding to aex::host::Allocate and aex::host::Deallocate.
 * @since 0.2.0
 */
[[nodiscard]] constexpr Allocator DefaultAllocator() noexcept {
    return Allocator{};
}

/** @brief Stateless allocation policy using the application's platform bindings. */
struct HostAllocator {
    /**
     * @brief Requests storage from the platform.
     * @param[in] layout Required size and alignment.
     * @return Aligned storage, or nullptr on failure.
     */
    [[nodiscard]] static void* allocate(Layout layout) noexcept { return host::Allocate(layout); }

    /**
     * @brief Returns storage to the platform.
     * @param[in] ptr Allocation to release, or nullptr.
     * @param[in] layout Original allocation layout.
     */
    static void deallocate(void* ptr, Layout layout) noexcept { host::Deallocate(ptr, layout); }
};

}  // namespace aex::memory
