/**
 * @file scoped.hpp
 * @brief Runs an armed cleanup action when leaving a scope.
 */
#pragma once
#include <concepts>
#include <functional>
#include <utility>

#include "aex/utilities/class_helper.hpp"

namespace aex {

/** @brief Accepts a callable that can be stored as a cleanup action. */
template <typename Types>
concept IsScopableFunction = std::constructible_from<std::function<void()>, Types>;

/**
 * @brief Runs a cleanup action once unless invalidated.
 *
 * The callable must not throw during destruction. Calling run() disarms the
 * guard before invoking the action. Only active() arms it again.
 */
class Scoped {
    using ScopedAction = std::function<void()>;

public:
    AEX_DISABLE_COPY_MOVE(Scoped);

    /**
     * @brief Arms the guard with a cleanup action.
     * @param[in] fn Action to run at scope exit.
     */
    template <IsScopableFunction Function>
    explicit Scoped(Function&& fn) : action_(std::forward<Function>(fn)) {}

    /** @brief Runs the pending cleanup, if any. */
    ~Scoped() noexcept { run(); }

    /** @brief Disarms the guard without invoking the action. */
    void invalidate() noexcept { is_valid_ = false; }

    /** @brief Arms the stored action again. */
    void active() noexcept { is_valid_ = true; }

    /** @brief Returns whether the guard has a pending action. */
    [[nodiscard]] bool is_activate() const noexcept { return is_valid_ && action_; }

    /**
     * @brief Replaces the action without changing the armed state.
     * @param[in] fn New cleanup action.
     */
    template <IsScopableFunction Function>
    void set_action(Function&& fn) {
        action_ = std::forward<Function>(fn);
    }

    /** @brief Disarms and invokes the pending action immediately. */
    void run() {
        if (is_activate()) {
            invalidate();
            action_();
        }
    }

private:
    ScopedAction action_;
    bool         is_valid_{true};
};

}  // namespace aex
