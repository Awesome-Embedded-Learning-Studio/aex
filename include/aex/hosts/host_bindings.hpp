/**
 * @file host_bindings.hpp
 * @author CharlieChen114514 (725610365@qq.com)
 * @brief Host binding entry points that each platform must provide.
 * @version 0.1
 * @date 2026-11-14
 *
 * @copyright Copyright (c) 2026
 *
 */
#pragma once

#include <aex/debug/source_location.hpp>
#include <aex/memory/layout.hpp>

namespace aex::host {

/**
 * @brief Reports a failed assertion through the consuming platform.
 *
 * The application, BSP, or platform adapter must provide exactly one definition
 * when this function is referenced. aex provides no default implementation.
 * The implementation must not return or throw. It can terminate the process,
 * reset the target, or halt execution according to platform policy.
 *
 * @param[in] k_message Failure message. May be null.
 * @param[in] location Source location captured at the call site.
 *
 * @since 0.1.0
 */
[[noreturn]] void AssertionFailed(const char*           k_message,
                                  debug::SourceLocation location = AEX_CURRENT_LOCATION) noexcept;

/**
 * @brief Allocates storage through the consuming platform's default allocator.
 *
 * The application, BSP, or platform adapter must provide exactly one definition
 * when this function is referenced (for example by default-constructing
 * aex::memory::Allocator). aex provides no default implementation. Returning
 * nullptr signals allocation failure without throwing.
 *
 * @param[in] layout Requested byte size and power-of-two alignment.
 * @return Pointer to aligned storage, or nullptr on failure.
 *
 * @since 0.2.0
 */
[[nodiscard]] void* Allocate(memory::Layout layout) noexcept;

/**
 * @brief Releases storage previously obtained from aex::host::Allocate.
 *
 * The application, BSP, or platform adapter must provide exactly one definition
 * when this function is referenced. Passing nullptr must be a no-op.
 *
 * @param[in] ptr Storage pointer returned by Allocate, or nullptr.
 * @param[in] layout Original layout passed to Allocate.
 *
 * @since 0.2.0
 */
void Deallocate(void* ptr, memory::Layout layout) noexcept;


}  // namespace aex::host
