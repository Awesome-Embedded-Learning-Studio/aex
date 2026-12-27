/**
 * @file host_alloc_binding_link_probe.cpp
 * @brief References the default Allocator constructor to verify platform allocation linkage.
 */
#include <aex/memory/allocator.hpp>

int main() {
    const aex::memory::Allocator kAlloc;
    const auto                   kLayout = aex::memory::Layout::of<int>();
    void*                        storage = kAlloc.allocate(kLayout);
    if (storage == nullptr) {
        return 1;
    }
    kAlloc.deallocate(storage, kLayout);
    return 0;
}
