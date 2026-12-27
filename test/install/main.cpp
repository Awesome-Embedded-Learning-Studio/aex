#include <aex/container/keymap.hpp>
#include <aex/memory/layout.hpp>
#include <utility>

// Only the installed core-only consumer should reject the host headers.
// Source-tree tools see the complete include directory.
#ifndef EXPECT_CORE_ONLY
#    include <aex/memory/weak_ptr/factory.hpp>
#elif __has_include(<aex/memory/weak_ptr.hpp>) || __has_include(<aex/hosts/host_bindings.hpp>)
#    error "Host headers installed in a core-only package"
#endif

static_assert(aex::memory::Layout::of<int>().is_valid());
static_assert(aex::container::KeyMap{std::pair{2, 7}}.find(2) == 7);

int main() {}
