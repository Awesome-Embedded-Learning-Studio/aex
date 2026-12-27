#include <aex/container/indexed_vector.hpp>
#include <aex/debug/source_location.hpp>
#include <aex/memory/layout.hpp>
#include <aex/proto/singleton/singleton.hpp>
#include <aex/runtimes/capables/arch.hpp>
#include <aex/runtimes/capables/base.hpp>
#include <aex/runtimes/capables/debugs.hpp>
#include <aex/runtimes/compiler.hpp>
#include <aex/runtimes/cpp_version.hpp>
#include <aex/runtimes/os.hpp>

static_assert(AEX_HAS_EXCEPTIONS == 0, "exceptions must be disabled in this target");
static_assert(AEX_HAS_RTTI == 0, "RTTI must be disabled in this target");
static_assert(AEX_HAS_HOSTED == 1, "this target builds as hosted");
static_assert(AEX_HAS_MESSAGES == 1, "messages follow hosted by default");
static_assert(aex::memory::Layout::of<int>().is_valid(), "Layout::of<int>() must be valid");

int main() {
    aex::indexed_vector<int> values{3, 5};
    values.set_cursor(1);
    values.prev();
    if (values.at_cursor() != 3) {
        return 1;
    }
    values.next();
    const auto& selected = values;
    using Single         = aex::Singleton<int>;
    Single::init(selected.at_cursor());
    const bool kOk = Single::instance() == 5;
    Single::reset();
    return kOk ? 0 : 2;
}
