/**
 * @file host_alloc_unused_link_probe.cpp
 * @brief Verifies that explicit custom and null allocators link without host::Allocate/Deallocate.
 */
#include <aex/memory/allocator.hpp>
#include <aex/memory/weak_ptr/factory.hpp>
#include <aex/runtimes/check.hpp>
#include <array>
#include <cstddef>
#include <cstdlib>

namespace aex::host {

// Deliberately defines only AssertionFailed; Allocate and Deallocate are omitted.
[[noreturn]] void AssertionFailed(const char* /*k_message*/,
                                  debug::SourceLocation /*location*/) noexcept {
    std::abort();
}

}  // namespace aex::host

namespace {

class StaticPool {
public:
    [[nodiscard]] void* allocate(aex::memory::Layout layout) noexcept {
        if (used_ || layout.size > buffer_.size() || layout.alignment > alignof(std::max_align_t)) {
            return nullptr;
        }
        used_ = true;
        return buffer_.data();
    }

    void deallocate(void* ptr, aex::memory::Layout /*layout*/) noexcept {
        if (ptr == buffer_.data()) {
            used_ = false;
        }
    }

private:
    alignas(std::max_align_t) std::array<std::byte, 64> buffer_{};
    bool used_ = false;
};

}  // namespace

int main() {
    aex::safety::Check(true, "unused allocator probe");

    const auto kNullAlloc = aex::memory::NullAllocator();
    if (kNullAlloc.allocate(aex::memory::Layout::of<int>()) != nullptr) {
        return 1;
    }

    StaticPool pool;
    const auto kPoolAlloc = aex::memory::Allocator::from(pool);
    const auto kLayout    = aex::memory::Layout::of<int>();
    void*      storage    = kPoolAlloc.allocate(kLayout);
    if (storage == nullptr) {
        return 2;
    }
    kPoolAlloc.deallocate(storage, kLayout);

    int                                                      owner = 42;
    aex::memory::WeakPtrFactory<int, aex::memory::Allocator> factory{&owner, kPoolAlloc};
    const auto                                               kHandle = factory.get_weak_ptr();
    if (kHandle.get() != &owner) {
        return 3;
    }
    factory.invalidate_weak_ptrs();
    return kHandle ? 4 : 0;
}
