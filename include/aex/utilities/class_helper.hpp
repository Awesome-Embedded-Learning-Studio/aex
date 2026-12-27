/**
 * @file class_helper.hpp
 * @brief Macros for disabling copy and move operations.
 */
#pragma once

/** @brief Deletes the copy constructor and copy assignment operator. */
#define AEX_DISABLE_COPY(Class)                                                                    \
    Class(const Class&)            = delete;                                                       \
    Class& operator=(const Class&) = delete

/** @brief Deletes both copy and move operations. */
#define AEX_DISABLE_COPY_MOVE(Class)                                                               \
    AEX_DISABLE_COPY(Class);                                                                       \
    Class(Class&&)            = delete;                                                            \
    Class& operator=(Class&&) = delete
