# Verify on-demand link behavior for aex::host::Allocate and aex::host::Deallocate:
# 1. Default-constructing Allocator links when host_bindings.cpp is supplied.
# 2. Default-constructing Allocator fails to link with missing Allocate/Deallocate when omitted.
# The independent explicit-pool executable tests consumers that omit both bindings.
set(build_command "${CMAKE_COMMAND}" --build "${AEX_TEST_BINARY_DIR}")
if(NOT "${AEX_TEST_CONFIG}" STREQUAL "")
    list(APPEND build_command --config "${AEX_TEST_CONFIG}")
endif()

execute_process(
    COMMAND ${build_command} --target aex_host_alloc_supplied
    RESULT_VARIABLE supplied_result
    OUTPUT_VARIABLE supplied_output
    ERROR_VARIABLE supplied_error)
if(NOT "${supplied_result}" STREQUAL "0")
    message(FATAL_ERROR
        "Allocator consumer with platform bindings failed to build:\n${supplied_output}\n${supplied_error}")
endif()

execute_process(
    COMMAND ${build_command} --target aex_host_alloc_missing
    RESULT_VARIABLE missing_result
    OUTPUT_VARIABLE missing_output
    ERROR_VARIABLE missing_error)
if("${missing_result}" STREQUAL "0")
    message(FATAL_ERROR "Default Allocator consumer linked without platform Allocate/Deallocate")
endif()
if(NOT "${missing_output}\n${missing_error}" MATCHES "Allocate")
    message(FATAL_ERROR
        "Default Allocator consumer failed for an unexpected reason:\n${missing_output}\n${missing_error}")
endif()
