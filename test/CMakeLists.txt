find_package(GTest CONFIG QUIET)

if(NOT GTest_FOUND)
    include(FetchContent)

    set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
    set(BUILD_GMOCK OFF CACHE BOOL "" FORCE)

    FetchContent_Declare(
        googletest
        GIT_REPOSITORY https://github.com/google/googletest.git
        GIT_TAG v1.17.0
        GIT_SHALLOW TRUE)

    FetchContent_MakeAvailable(googletest)
endif()

# These tests include headers, not modules. In particular, Ninja must not build
# the hosted standard library module with the freestanding probe's flags.
set(CMAKE_CXX_SCAN_FOR_MODULES OFF)

set(AEX_TEST_SOURCES
    container/indexed_vector_test.cpp
    container/keymap_test.cpp
    container/mpsc_queue_test.cpp
    proto/singleton_test.cpp
    utilities/scoped_test.cpp
    runtimes/runtimes_test.cpp
    debug/source_location_test.cpp
    memory/layout_test.cpp)

find_package(Threads REQUIRED)
set(AEX_TEST_LIBRARIES aex::core Threads::Threads)

if(TARGET aex::host)
    list(APPEND AEX_TEST_SOURCES
        memory/allocator_test.cpp
        memory/weak_ptr_test.cpp
        runtimes/check_test.cpp
        support/host_bindings.cpp)
    list(APPEND AEX_TEST_LIBRARIES aex::host)
endif()

add_executable(aex_tests ${AEX_TEST_SOURCES})
target_link_libraries(aex_tests PRIVATE ${AEX_TEST_LIBRARIES} GTest::gtest_main)
aex_set_warnings(aex_tests)

include(GoogleTest)
gtest_discover_tests(aex_tests)

if(AEX_INSTALL AND AEX_MASTER_PROJECT)
    set(package_dir "${CMAKE_CURRENT_BINARY_DIR}/package-${AEX_BUILD_HOST}/$<CONFIG>")
    add_test(NAME Package.Install COMMAND ${CMAKE_COMMAND} --install "${CMAKE_BINARY_DIR}"
        --prefix "${package_dir}/prefix" --config "$<CONFIG>")
    set_tests_properties(Package.Install PROPERTIES FIXTURES_SETUP installed_package RUN_SERIAL TRUE)
    add_test(NAME Package.Consumer COMMAND ${CMAKE_CTEST_COMMAND}
        --build-and-test "${CMAKE_CURRENT_SOURCE_DIR}/install" "${package_dir}/consumer"
        --build-generator "${CMAKE_GENERATOR}"
        --build-options "-DCMAKE_CXX_COMPILER=${CMAKE_CXX_COMPILER}"
            "-Daex_DIR=${package_dir}/prefix/${CMAKE_INSTALL_LIBDIR}/cmake/aex"
            "-DEXPECT_HOST=${AEX_BUILD_HOST}")
    set_tests_properties(Package.Consumer PROPERTIES FIXTURES_REQUIRED installed_package)
endif()

add_executable(aex_source_location_fallback
    debug/source_location_fallback_test.cpp)
target_link_libraries(aex_source_location_fallback PRIVATE aex::core)
target_compile_definitions(aex_source_location_fallback PRIVATE AEX_HAS_SOURCE_LOCATION=0)
aex_set_warnings(aex_source_location_fallback)

add_test(NAME SourceLocation.Fallback COMMAND aex_source_location_fallback)

if(TARGET aex::host)
    # These consumers are built by CTest only. The missing-binding target must
    # fail to link, so it cannot participate in the default build.
    add_executable(aex_host_binding_missing EXCLUDE_FROM_ALL
        hosts/host_binding_link_probe.cpp)
    target_link_libraries(aex_host_binding_missing PRIVATE aex::host)
    aex_set_warnings(aex_host_binding_missing)

    add_executable(aex_host_binding_supplied EXCLUDE_FROM_ALL
        hosts/host_binding_link_probe.cpp
        support/host_bindings.cpp)
    target_link_libraries(aex_host_binding_supplied PRIVATE aex::host)
    aex_set_warnings(aex_host_binding_supplied)

    add_test(NAME HostBindings.RequiresPlatformDefinition
        COMMAND ${CMAKE_COMMAND}
            "-DAEX_TEST_BINARY_DIR=${CMAKE_BINARY_DIR}"
            "-DAEX_TEST_CONFIG=$<CONFIG>"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/hosts/check_binding_link.cmake")
    set_tests_properties(HostBindings.RequiresPlatformDefinition PROPERTIES RUN_SERIAL TRUE)

    add_executable(aex_host_alloc_missing EXCLUDE_FROM_ALL
        hosts/host_alloc_binding_link_probe.cpp)
    target_link_libraries(aex_host_alloc_missing PRIVATE aex::host)
    aex_set_warnings(aex_host_alloc_missing)

    add_executable(aex_host_alloc_supplied EXCLUDE_FROM_ALL
        hosts/host_alloc_binding_link_probe.cpp
        support/host_bindings.cpp)
    target_link_libraries(aex_host_alloc_supplied PRIVATE aex::host)
    aex_set_warnings(aex_host_alloc_supplied)

    add_executable(aex_host_alloc_unused hosts/host_alloc_unused_link_probe.cpp)
    target_link_libraries(aex_host_alloc_unused PRIVATE aex::host)
    aex_set_warnings(aex_host_alloc_unused)
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(aex_host_alloc_unused PRIVATE -fno-exceptions -fno-rtti)
    endif()
    add_test(NAME HostBindings.ExplicitPoolWithoutHostAllocation COMMAND aex_host_alloc_unused)

    add_test(NAME HostBindings.AllocatorRequiresPlatformDefinitionOnDemand
        COMMAND ${CMAKE_COMMAND}
            "-DAEX_TEST_BINARY_DIR=${CMAKE_BINARY_DIR}"
            "-DAEX_TEST_CONFIG=$<CONFIG>"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/hosts/check_alloc_binding_link.cmake")
    set_tests_properties(HostBindings.AllocatorRequiresPlatformDefinitionOnDemand PROPERTIES RUN_SERIAL TRUE)
endif()

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    add_executable(aex_noexceptions_smoke
        freestanding/noexceptions_smoke.cpp)
    target_link_libraries(aex_noexceptions_smoke PRIVATE aex::core Threads::Threads)
    target_compile_options(aex_noexceptions_smoke PRIVATE -fno-exceptions -fno-rtti)
    aex_set_warnings(aex_noexceptions_smoke)
    add_test(NAME Runtimes.NoExceptions COMMAND aex_noexceptions_smoke)

    add_executable(aex_freestanding_smoke
        freestanding/freestanding_smoke.cpp)
    target_link_libraries(aex_freestanding_smoke PRIVATE aex::core)
    target_compile_options(aex_freestanding_smoke PRIVATE
        -ffreestanding -fno-exceptions -fno-rtti -fno-threadsafe-statics)
    aex_set_warnings(aex_freestanding_smoke)
    add_test(NAME Runtimes.Freestanding COMMAND aex_freestanding_smoke)
endif()
