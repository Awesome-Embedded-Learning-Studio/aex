/**
 * @file    singleton.hpp
 * @brief   Thread-safe singleton with explicit initialization.
 *
 * Provides a singleton implementation that requires explicit initialization
 * via init() before accessing the instance. A mutex serializes initialization
 * and lookup within each lifetime.
 *
 * @author  CFDesktop Team
 * @date    2026-02-20
 * @version 0.13.1
 * @since   0.1
 * @ingroup base_singleton
 */

#pragma once
#include <aex/runtimes/capables/base.hpp>
#include <exception>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <utility>

namespace aex {

/**
 * @brief  Thread-safe singleton with explicit initialization.
 *
 * Concurrent calls to init() share the first successfully constructed object.
 * Construction and destruction must not reenter this singleton.
 *
 * @tparam T Type of the singleton instance.
 *
 * @ingroup base_singleton
 *
 * @note Call reset() only after all users have stopped using the object.
 *
 * @warning Access before initialization throws or terminates without exceptions.
 *
 * @code
 * class MyClass {
 * public:
 *     MyClass(int value) : value_(value) {}
 *     void doSomething() {}
 * private:
 *     int value_;
 * };
 *
 * using MySingleton = Singleton<MyClass>;
 * MySingleton::init(42);
 * MySingleton::instance().doSomething();
 * @endcode
 */
template <typename T>
class Singleton {
public:
    /**
     * @brief  Initializes the singleton with the provided arguments.
     *
     * Constructs the singleton instance once, subsequent calls return the
     * existing instance until reset() ends its lifetime.
     *
     * @tparam  Args Types of constructor arguments.
     * @param[in] args Arguments to forward to T's constructor.
     * @return        Reference to the initialized singleton instance.
     * @throws        Propagates construction failures when exceptions are enabled.
     * @note          A failed construction leaves the singleton uninitialized.
     * @warning       Calling init() twice has no effect; the first instance is kept.
     * @since         N/A
     * @ingroup       none
     */
    template <typename... Args>
    static T& init(Args&&... args) {
        const std::scoped_lock kLock{g_mutex};
        auto&                  value = storage();
        if (!value) {
            value.emplace(std::forward<Args>(args)...);
        }
        return *value;
    }

    /**
     * @brief  Returns the singleton instance.
     *
     * Requires that init() has been called first.
     *
     * @return Reference to the singleton instance.
     * @throws std::logic_error if uninitialized and exceptions are enabled.
     * @note   Terminates on uninitialized access when exceptions are disabled.
     * @warning Must call init() before accessing instance().
     * @since  0.1
     * @ingroup base_singleton
     */
    [[nodiscard]] static T& instance() {
        const std::scoped_lock kLock{g_mutex};
        auto&                  value = storage();
        if (!value) {
#if AEX_HAS_EXCEPTIONS
            throw std::logic_error("Singleton not initialized. Call init() first.");
#else
            std::terminate();
#endif
        }
        return *value;
    }

    /**
     * @brief  Resets the singleton instance.
     *
     * Destroys the current instance and allows re-initialization via init().
     *
     * @throws None
     * @note   After calling reset(), init() must be called again before
     *         accessing instance().
     * @warning The caller must exclude concurrent use, including all returned references.
     * @since  0.1
     * @ingroup base_singleton
     */
    static void reset() {
        const std::scoped_lock kLock{g_mutex};
        storage().reset();
    }

    Singleton(const Singleton&)            = delete;
    Singleton& operator=(const Singleton&) = delete;

protected:
    Singleton()          = default;
    virtual ~Singleton() = default;

private:
    /** @brief Stores the object in place once T is complete. */
    static std::optional<T>& storage() {
        static std::optional<T> value;
        return value;
    }

    inline static std::mutex g_mutex;
};

}  // namespace aex
