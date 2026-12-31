#pragma once

// FBT Relay takeover: apply the same per-role position/rotation offsets that
// the GUI writes to %APPDATA%\vrcal\custom_offsets.json directly to the
// original SlimeVR trackers inside the SteamVR driver.

#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>

#include <openvr_driver.h>
#include <simdjson.h>

namespace FbtTakeover {

struct Quat {
    double w = 1.0, x = 0.0, y = 0.0, z = 0.0;
};

inline Quat Mul(const Quat& a, const Quat& b) {
    return {
        a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
        a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
        a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
        a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
    };
}

inline Quat AxisAngle(const std::array<double, 3>& axis, double degrees) {
    const double half = degrees * 0.5 * 3.14159265358979323846 / 180.0;
    const double s = std::sin(half);
    return { std::cos(half), axis[0] * s, axis[1] * s, axis[2] * s };
}

struct Offset {
    std::array<double, 3> pos{ 0.0, 0.0, 0.0 };
    std::array<double, 3> rot{ 0.0, 0.0, 0.0 };
};

class Offsets {
public:
    static Offsets& Get() {
        static Offsets instance;
        return instance;
    }

    // Takes a server-space tracker pose and applies the GUI's offsets to it.
    // The body yaw basis is derived from the unmodified WAIST/CHEST pose, just
    // like Bridge._body_yaw_basis() did before the takeover.
    void Apply(
        const std::string& serial,
        double& px,
        double& py,
        double& pz,
        Quat& q
    ) {
        std::lock_guard<std::mutex> lock(mutex_);
        RefreshLocked();
        const auto now = std::chrono::steady_clock::now();
        if (serial == "human://WAIST") {
            waist_ = q;
            waist_at_ = now;
        } else if (serial == "human://CHEST") {
            chest_ = q;
            chest_at_ = now;
        }

        if (!enabled_) {
            return;
        }
        // custom_offsets.json is keyed by role name (WAIST, CHEST, ...);
        // tracker serials are human://WAIST, human://CHEST, ...
        const std::string prefix = "human://";
        if (serial.rfind(prefix, 0) != 0) {
            return;
        }
        const std::string role = serial.substr(prefix.size());
        if (!RoleEnabledLocked(role)) {
            return;
        }
        const auto it = offsets_.find(role);
        if (it == offsets_.end()) {
            return;
        }

        std::optional<Quat> body;
        if (waist_at_.time_since_epoch().count() != 0 &&
            now - waist_at_ < std::chrono::milliseconds(500)) {
            body = waist_;
        } else if (chest_at_.time_since_epoch().count() != 0 &&
            now - chest_at_ < std::chrono::milliseconds(500)) {
            body = chest_;
        }
        if (!body.has_value()) {
            // No fresh torso orientation yet. This only happens for the first
            // few messages after connect / when the waist and chest are off.
            body = q;
        }

        // Incoming quaternions use OpenVR axes: +Y up, -Z forward.  Extract the
        // body's yaw with a swing-twist decomposition around the vertical axis.
        // Projecting the forward vector onto the horizontal plane becomes
        // unstable when the torso is nearly vertical (lying down), flipping the
        // right/forward axes and making offset positions slide sideways.
        const Quat& b = *body;
        const double twist_norm = std::hypot(b.w, b.y);
        std::array<double, 3> right = last_right_;
        std::array<double, 3> forward = last_forward_;
        if (twist_norm > 1e-6) {
            const double inv = 1.0 / (twist_norm * twist_norm);
            const double cos_yaw = (b.w * b.w - b.y * b.y) * inv;
            const double sin_yaw = 2.0 * b.w * b.y * inv;
            right = { cos_yaw, 0.0, -sin_yaw };
            forward = { -sin_yaw, 0.0, -cos_yaw };
            last_right_ = right;
            last_forward_ = forward;
        } else {
            // Upside-down torso: keep the last stable horizontal heading.
        }
        const std::array<double, 3> up{ 0.0, 1.0, 0.0 };

        const auto& o = it->second;
        const double in_px = px, in_py = py, in_pz = pz;
        px += right[0] * o.pos[0] + up[0] * o.pos[1] + forward[0] * o.pos[2];
        py += right[1] * o.pos[0] + up[1] * o.pos[1] + forward[1] * o.pos[2];
        pz += right[2] * o.pos[0] + up[2] * o.pos[1] + forward[2] * o.pos[2];

        if (std::abs(o.rot[0]) + std::abs(o.rot[1]) + std::abs(o.rot[2]) > 1e-9) {
            // Same order as the old bridge: Ry(yaw) * Rx(pitch) * Rz(roll),
            // then multiplied on the left of the tracker's orientation.
            Quat delta = Mul(AxisAngle(up, o.rot[1]), AxisAngle(right, o.rot[0]));
            delta = Mul(delta, AxisAngle(forward, o.rot[2]));
            q = Mul(delta, q);
        }
        if (debug_remaining_ > 0) {
            --debug_remaining_;
            const double dx = px - in_px, dy = py - in_py, dz = pz - in_pz;
            char line[384];
            std::snprintf(
                line,
                sizeof(line),
                "fbtrelay takeover: %s applied body_delta=(%.4f, %.4f, %.4f) "
                "in=(%.4f, %.4f, %.4f) out=(%.4f, %.4f, %.4f)",
                serial.c_str(),
                dx * right[0] + dy * right[1] + dz * right[2],
                dx * up[0] + dy * up[1] + dz * up[2],
                dx * forward[0] + dy * forward[1] + dz * forward[2],
                in_px,
                in_py,
                in_pz,
                px,
                py,
                pz
            );
            vr::VRDriverLog()->Log(line);
        }
    }

private:
    Offsets() = default;

    static std::string ConfigPath() {
        const char* appdata = std::getenv("APPDATA");
        if (!appdata) {
            return {};
        }
        return std::string(appdata) + "\\vrcal\\custom_offsets.json";
    }

    static std::string SettingsPath() {
        const char* appdata = std::getenv("APPDATA");
        if (!appdata) {
            return {};
        }
        return std::string(appdata) + "\\vrcal\\settings.json";
    }

    bool RoleEnabledLocked(std::string_view role) const {
        if (!roles_filter_active_) {
            return true;
        }
        return enabled_roles_.find(std::string(role)) != enabled_roles_.end();
    }

    void RefreshLocked() {
        const auto now = std::chrono::steady_clock::now();
        if (now - last_check_ < std::chrono::milliseconds(100)) {
            return;
        }
        last_check_ = now;
        RefreshOffsetsLocked();
        RefreshRolesLocked();
    }

    void RefreshOffsetsLocked() {
        const std::string path = ConfigPath();
        std::error_code ec;
        const auto mtime = std::filesystem::last_write_time(path, ec);
        if (ec) {
            enabled_ = false;
            offsets_.clear();
            file_mtime_ = {};
            return;
        }
        if (mtime == file_mtime_) {
            return;
        }
        file_mtime_ = mtime;

        simdjson::dom::parser parser;
        simdjson::dom::element doc;
        if (parser.load(path).get(doc) != simdjson::SUCCESS) {
            return;
        }

        bool enabled = true;
        simdjson::dom::element enabled_el;
        if (doc["enabled"].get(enabled_el) == simdjson::SUCCESS) {
            bool value = true;
            if (enabled_el.get_bool().get(value) == simdjson::SUCCESS) {
                enabled = value;
            }
        }

        std::unordered_map<std::string, Offset> parsed;
        simdjson::dom::object offsets_obj;
        if (doc["offsets"].get_object().get(offsets_obj) == simdjson::SUCCESS) {
            for (auto field : offsets_obj) {
                std::string_view key = field.key;
                simdjson::dom::object entry;
                if (field.value.get_object().get(entry) != simdjson::SUCCESS) {
                    continue;
                }
                Offset offset;
                simdjson::dom::array arr;
                if (entry["pos"].get_array().get(arr) == simdjson::SUCCESS) {
                    int i = 0;
                    for (auto value : arr) {
                        double number = 0.0;
                        if (value.get_double().get(number) == simdjson::SUCCESS && i < 3) {
                            offset.pos[i++] = number;
                        }
                    }
                }
                if (entry["rot"].get_array().get(arr) == simdjson::SUCCESS) {
                    int i = 0;
                    for (auto value : arr) {
                        double number = 0.0;
                        if (value.get_double().get(number) == simdjson::SUCCESS && i < 3) {
                            offset.rot[i++] = number;
                        }
                    }
                }
                parsed[std::string(key)] = offset;
            }
        }

        offsets_ = std::move(parsed);
        enabled_ = enabled;
        debug_remaining_ = enabled ? 12 : 0;
        vr::VRDriverLog()->Log("fbtrelay takeover: custom offsets loaded\n");
    }

    void RefreshRolesLocked() {
        const std::string path = SettingsPath();
        std::error_code ec;
        const auto mtime = std::filesystem::last_write_time(path, ec);
        if (ec) {
            roles_filter_active_ = false;
            enabled_roles_.clear();
            settings_mtime_ = {};
            return;
        }
        if (mtime == settings_mtime_) {
            return;
        }
        settings_mtime_ = mtime;

        simdjson::dom::parser parser;
        simdjson::dom::element doc;
        if (parser.load(path).get(doc) != simdjson::SUCCESS) {
            return;
        }

        simdjson::dom::array roles;
        if (doc["roles"].get_array().get(roles) != simdjson::SUCCESS) {
            roles_filter_active_ = false;
            enabled_roles_.clear();
            return;
        }

        std::unordered_set<std::string> parsed;
        for (auto value : roles) {
            std::string_view role;
            if (value.get_string().get(role) == simdjson::SUCCESS) {
                parsed.emplace(role);
            }
        }
        enabled_roles_ = std::move(parsed);
        roles_filter_active_ = true;
        vr::VRDriverLog()->Log("fbtrelay takeover: tracker roles loaded\n");
    }

    std::mutex mutex_;
    std::unordered_map<std::string, Offset> offsets_;
    std::unordered_set<std::string> enabled_roles_;
    bool roles_filter_active_ = false;
    bool enabled_ = false;
    std::chrono::steady_clock::time_point last_check_{};
    std::filesystem::file_time_type file_mtime_{};
    std::filesystem::file_time_type settings_mtime_{};

    Quat waist_;
    Quat chest_;
    std::chrono::steady_clock::time_point waist_at_{};
    std::chrono::steady_clock::time_point chest_at_{};
    std::array<double, 3> last_right_{ 1.0, 0.0, 0.0 };
    std::array<double, 3> last_forward_{ 0.0, 0.0, -1.0 };
    int debug_remaining_ = 0;
};

}  // namespace FbtTakeover
