#include <aex/container/keymap.hpp>
#include <aex/debug/source_location.hpp>
#include <aex/memory/layout.hpp>
#include <aex/runtimes/capables/arch.hpp>
#include <aex/runtimes/capables/base.hpp>
#include <aex/runtimes/capables/debugs.hpp>
#include <aex/runtimes/compiler.hpp>
#include <aex/runtimes/cpp_version.hpp>
#include <aex/runtimes/os.hpp>
#include <utility>

static_assert(AEX_HAS_EXCEPTIONS == 0, "exceptions cannot be used in a freestanding target");
static_assert(AEX_HAS_RTTI == 0, "RTTI cannot be used in a freestanding target");
static_assert(AEX_HAS_HOSTED == 0, "this target builds as freestanding");
static_assert(AEX_HAS_MESSAGES == 0, "messages are disabled in a freestanding build");
static_assert(aex::container::KeyMap{std::pair{2, 20}, std::pair{1, 10}}.find(1) == 10);
static_assert(aex::memory::Layout::of<int>().is_valid(), "Layout::of<int>() must be valid");

// In freestanding mode Clang otherwise mangles the entry expected by the test runner.
// NOLINTNEXTLINE(misc-use-internal-linkage, readability-identifier-naming)
extern "C" int main() {
    const auto kLocation = AEX_CURRENT_LOCATION;
    return kLocation.line() == 0 ? 1 : 0;
}
