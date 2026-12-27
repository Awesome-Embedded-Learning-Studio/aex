/**
 * @file host_bindings.cpp
 * @brief Test-only host bindings, not part of the installed library.
 */
#include <aex/hosts/host_bindings.hpp>
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <new>

namespace aex::host {

[[noreturn]] void AssertionFailed(const char* k_message, debug::SourceLocation location) noexcept {
    const char* message = k_message != nullptr ? k_message : "";
    const char* file    = location.file_name() != nullptr ? location.file_name() : "<unknown>";

    char line_buffer[16];
    auto result = std::to_chars(line_buffer, line_buffer + sizeof(line_buffer), location.line());
    if (result.ec != std::errc{}) {
        line_buffer[0] = '?';
        result.ptr     = line_buffer + 1;
    }

    std::fputs(file, stderr);
    std::fputc(':', stderr);
    std::fwrite(line_buffer, 1, static_cast<std::size_t>(result.ptr - line_buffer), stderr);
    std::fputs(": assertion failed: ", stderr);
    std::fputs(message, stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);
    std::abort();
}

[[nodiscard]] void* Allocate(memory::Layout layout) noexcept {
    if (!layout.is_valid() || layout.size == 0) {
        return nullptr;
    }
    return ::operator new(layout.size, std::align_val_t{layout.alignment}, std::nothrow);
}

void Deallocate(void* ptr, memory::Layout layout) noexcept {
    if (ptr == nullptr || !layout.is_valid() || layout.size == 0) {
        return;
    }
    ::operator delete(ptr, layout.size, std::align_val_t{layout.alignment});
}

}  // namespace aex::host
