#pragma once

// FBT Relay takeover: short-lived pose overrides for the original SlimeVR
// trackers.  The existing Python bridge sends its synthetic VRChat calibration
// T-pose over \\.\pipe\fbtrelay in the same fixed frame format it used for the
// old fbtrelay:// proxies.  The driver applies those matrices to the original
// human:// devices for a short time window, then automatically returns to the
// live SlimeVR stream.

#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <mutex>
#include <string_view>

#include <openvr_driver.h>

namespace FbtTakeover {

inline constexpr int kTrackerCount = 8;
inline constexpr const char* kRoleSerials[kTrackerCount] = {
    "human://WAIST",
    "human://LEFT_FOOT",
    "human://RIGHT_FOOT",
    "human://LEFT_KNEE",
    "human://RIGHT_KNEE",
    "human://CHEST",
    "human://LEFT_ELBOW",
    "human://RIGHT_ELBOW",
};

inline int RoleSlot(std::string_view serial) {
    for (int i = 0; i < kTrackerCount; ++i) {
        if (serial == kRoleSerials[i]) {
            return i;
        }
    }
    return -1;
}

inline vr::HmdQuaternion_t QuatFromMatrix34(const vr::HmdMatrix34_t& mat) {
    const float r00 = mat.m[0][0], r01 = mat.m[0][1], r02 = mat.m[0][2];
    const float r10 = mat.m[1][0], r11 = mat.m[1][1], r12 = mat.m[1][2];
    const float r20 = mat.m[2][0], r21 = mat.m[2][1], r22 = mat.m[2][2];
    const float trace = r00 + r11 + r22;
    vr::HmdQuaternion_t q{ 1.0, 0.0, 0.0, 0.0 };
    if (trace > 0.0f) {
        const float s = std::sqrt(trace + 1.0f) * 2.0f;
        q.w = 0.25f * s;
        q.x = (r21 - r12) / s;
        q.y = (r02 - r20) / s;
        q.z = (r10 - r01) / s;
    } else if (r00 > r11 && r00 > r22) {
        const float s = std::sqrt(1.0f + r00 - r11 - r22) * 2.0f;
        q.w = (r21 - r12) / s;
        q.x = 0.25f * s;
        q.y = (r01 + r10) / s;
        q.z = (r02 + r20) / s;
    } else if (r11 > r22) {
        const float s = std::sqrt(1.0f + r11 - r00 - r22) * 2.0f;
        q.w = (r02 - r20) / s;
        q.x = (r01 + r10) / s;
        q.y = 0.25f * s;
        q.z = (r12 + r21) / s;
    } else {
        const float s = std::sqrt(1.0f + r22 - r00 - r11) * 2.0f;
        q.w = (r10 - r01) / s;
        q.x = (r02 + r20) / s;
        q.y = (r12 + r21) / s;
        q.z = 0.25f * s;
    }
    return q;
}

struct OverrideFrame {
    bool valid = false;
    float m[12]{};
};

class Overrides {
public:
    static Overrides& Get() {
        static Overrides instance;
        return instance;
    }

    void Publish(const std::array<OverrideFrame, kTrackerCount>& frame) {
        std::lock_guard<std::mutex> lock(mutex_);
        frame_ = frame;
        expires_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(300);
        active_ = true;
    }

    bool TryGet(int slot, vr::HmdMatrix34_t& mat, bool& valid) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (!active_) {
            return false;
        }
        if (std::chrono::steady_clock::now() > expires_) {
            active_ = false;
            return false;
        }
        if (slot < 0 || slot >= kTrackerCount) {
            return false;
        }
        valid = frame_[slot].valid;
        std::memset(&mat, 0, sizeof(mat));
        for (int r = 0; r < 3; ++r) {
            for (int c = 0; c < 4; ++c) {
                mat.m[r][c] = frame_[slot].m[r * 4 + c];
            }
        }
        return true;
    }

private:
    std::mutex mutex_;
    std::array<OverrideFrame, kTrackerCount> frame_{};
    std::chrono::steady_clock::time_point expires_{};
    bool active_ = false;
};

}  // namespace FbtTakeover
