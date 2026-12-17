// FBT Relay OpenVR driver: publishes 8 SteamVR trackers with explicit roles.
// Poses are received from the bridge over a named pipe.
#include <windows.h>

#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "openvr_driver.h"

using namespace vr;

namespace {

static const std::string& LogPath() {
    static const std::string path = []() {
        const char* appdata = std::getenv("APPDATA");
        if (appdata) {
            const std::string dir = std::string(appdata) + "\\vrcal";
            CreateDirectoryA(dir.c_str(), nullptr);
            return dir + "\\driver.log";
        }
        return std::string("vrcal.log");
    }();
    return path;
}

void FileLog(const char* fmt, ...) {
    FILE* f = nullptr;
    if (fopen_s(&f, LogPath().c_str(), "a") == 0 && f) {
        va_list args;
        va_start(args, fmt);
        vfprintf(f, fmt, args);
        va_end(args);
        fprintf(f, "\n");
        fclose(f);
    }
}

constexpr const char* kPipeName = "\\\\.\\pipe\\fbtrelay";
constexpr uint32_t kMagic = 0x46425452;  // 'FBTR'
constexpr uint32_t kTrackerCount = 8;

struct TrackerSpec {
    const char* serial;
    const char* controller_type;
    const char* model;
};

// Order matches SlimeVR/VRChat OSC indices: hips, lfoot, rfoot, lknee, rknee, chest, lelbow, relbow
constexpr TrackerSpec kSpecs[kTrackerCount] = {
    {"fbtrelay://WAIST", "vive_tracker_waist", "FBT Relay Waist"},
    {"fbtrelay://LEFT_FOOT", "vive_tracker_left_foot", "FBT Relay Left Foot"},
    {"fbtrelay://RIGHT_FOOT", "vive_tracker_right_foot", "FBT Relay Right Foot"},
    {"fbtrelay://LEFT_KNEE", "vive_tracker_left_knee", "FBT Relay Left Knee"},
    {"fbtrelay://RIGHT_KNEE", "vive_tracker_right_knee", "FBT Relay Right Knee"},
    {"fbtrelay://CHEST", "vive_tracker_chest", "FBT Relay Chest"},
    {"fbtrelay://LEFT_ELBOW", "vive_tracker_left_elbow", "FBT Relay Left Elbow"},
    {"fbtrelay://RIGHT_ELBOW", "vive_tracker_right_elbow", "FBT Relay Right Elbow"},
};

struct FrameHeader {
    uint32_t magic;
    uint32_t count;
};

bool ReadFull(HANDLE pipe, void* buffer, DWORD size) {
    DWORD total = 0;
    while (total < size) {
        DWORD got = 0;
        if (!ReadFile(pipe, static_cast<char*>(buffer) + total, size - total, &got, nullptr) || got == 0) {
            return false;
        }
        total += got;
    }
    return true;
}

struct TrackerView {
    uint32_t index;
    uint32_t valid;
    float m[12];
};

HmdQuaternion_t QuatFromMatrix(const HmdMatrix34_t& mat) {
    const float r00 = mat.m[0][0], r01 = mat.m[0][1], r02 = mat.m[0][2];
    const float r10 = mat.m[1][0], r11 = mat.m[1][1], r12 = mat.m[1][2];
    const float r20 = mat.m[2][0], r21 = mat.m[2][1], r22 = mat.m[2][2];
    const float trace = r00 + r11 + r22;
    HmdQuaternion_t q{0.0, 0.0, 0.0, 1.0};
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

class TrackerDevice : public ITrackedDeviceServerDriver {
public:
    TrackerDevice(uint32_t id, const TrackerSpec& spec) : id_(id), spec_(spec) {
        pose_.qWorldFromDriverRotation.w = 1.0;
        pose_.qDriverFromHeadRotation.w = 1.0;
        pose_.vecPosition[0] = pose_.vecPosition[1] = pose_.vecPosition[2] = 0.0;
        pose_.qRotation.w = 1.0;
        pose_.result = TrackingResult_Running_OutOfRange;
        pose_.poseIsValid = false;
        pose_.deviceIsConnected = false;
    }

    EVRInitError Activate(uint32_t unObjectId) override {
        object_id_ = unObjectId;
        auto* ctx = VRDriverContext();
        EVRInitError iface_err = VRInitError_None;
        void* props_iface = ctx->GetGenericInterface(IVRProperties_Version, &iface_err);
        auto* props = VRProperties();
        const auto container = props->TrackedDeviceToPropertyContainer(unObjectId);
    const int e1 = (int)props->SetStringProperty(container, Prop_TrackingSystemName_String, "fbtrelay");
        const int e2 = (int)props->SetStringProperty(container, Prop_SerialNumber_String, spec_.serial);
        const int e3 = (int)props->SetStringProperty(container, Prop_ModelNumber_String, spec_.model);
        const int e4 = (int)props->SetStringProperty(container, Prop_ControllerType_String, spec_.controller_type);
    const int e5 = (int)props->SetStringProperty(container, Prop_ManufacturerName_String, "FBT Relay");
        const int e6 = (int)props->SetStringProperty(container, Prop_InputProfilePath_String, "{htc}/input/vive_tracker_profile.json");
        // Use the same model as the SlimeVR trackers; the bare name without the
        // {htc}/rendermodels/ prefix fails to resolve in VRChat (InvalidModel).
        const int e7 = (int)props->SetStringProperty(
            container, Prop_RenderModelName_String,
            "{htc}/rendermodels/vr_tracker_vive_1_0");
        // Virtual trackers have no real battery, but OVRAS's tracker overlay
        // only draws a proper battery icon when the device reports battery data.
        const int e8 = (int)props->SetBoolProperty(
            container, Prop_DeviceProvidesBatteryStatus_Bool, true);
        const int e9 = (int)props->SetFloatProperty(
            container, Prop_DeviceBatteryPercentage_Float, 0.9f);
        FileLog("Activate id=%u serial=%s container=%u errors=%d,%d,%d,%d,%d,%d,%d,%d,%d",
                unObjectId, spec_.serial, (unsigned)container, e1, e2, e3, e4, e5, e6, e7, e8, e9);
    VRDriverLog()->Log("fbtrelay: tracker activated\n");
        return VRInitError_None;
    }

    void Deactivate() override {}
    void EnterStandby() override {}
    void* GetComponent(const char* pchComponentNameAndVersion) override { return nullptr; }
    void DebugRequest(const char* pchRequest, char* pchResponseBuffer, uint32_t unResponseBufferSize) override {}

    DriverPose_t GetPose() override {
        std::lock_guard<std::mutex> lock(mutex_);
        return pose_;
    }

    void Update(const HmdMatrix34_t& mat, bool valid) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto q = QuatFromMatrix(mat);
        pose_.vecPosition[0] = mat.m[0][3];
        pose_.vecPosition[1] = mat.m[1][3];
        pose_.vecPosition[2] = mat.m[2][3];
        pose_.qRotation = q;
        pose_.poseIsValid = valid;
        pose_.result = valid ? TrackingResult_Running_OK : TrackingResult_Running_OutOfRange;
        pose_.deviceIsConnected = valid;
        ++counter_;
    }

    uint32_t object_id() const { return object_id_; }
    bool activated() const { return object_id_ != 0; }

    // SteamVR rebinds the controller type from tracker roles after Activate; re-apply ours periodically.
    void ReapplyType() {
        if (!object_id_) return;
        auto* props = VRProperties();
        const auto container = props->TrackedDeviceToPropertyContainer(object_id_);
        const int e = (int)props->SetStringProperty(container, Prop_ControllerType_String, spec_.controller_type);
        if (e != 0) FileLog("ReapplyType %s err=%d", spec_.serial, e);
    }

private:
    uint32_t id_;
    uint32_t object_id_ = 0;
    TrackerSpec spec_;
    std::mutex mutex_;
    DriverPose_t pose_{};
    uint32_t counter_ = 0;
};

class Provider : public IServerTrackedDeviceProvider {
public:
    EVRInitError Init(IVRDriverContext* pDriverContext) override {
        VR_INIT_SERVER_DRIVER_CONTEXT(pDriverContext);
        driver_host_ = VRServerDriverHost();
    VRDriverLog()->Log("fbtrelay: driver init\n");
        running_ = true;
        // Delay adding devices so SlimeVR's trackers keep the low device indices;
        // otherwise SlimeVR's SteamVR bridge loses its device mapping.
        startup_thread_ = std::thread([this]() { DelayedStart(); });
        return VRInitError_None;
    }

    void DelayedStart() {
        std::this_thread::sleep_for(std::chrono::seconds(5));
        if (!running_) return;
        for (uint32_t i = 0; i < kTrackerCount; ++i) {
            auto device = std::make_unique<TrackerDevice>(i, kSpecs[i]);
            const bool added = driver_host_->TrackedDeviceAdded(kSpecs[i].serial,
                                                                TrackedDeviceClass_GenericTracker,
                                                                device.get());
            if (!added) {
    VRDriverLog()->Log("fbtrelay: TrackedDeviceAdded failed\n");
                continue;
            }
            devices_.push_back(std::move(device));
        }
        FileLog("devices added: %zu", devices_.size());
        PipeLoop();
    }

    void Cleanup() override {
        running_ = false;
        if (startup_thread_.joinable()) startup_thread_.join();
        devices_.clear();
        VR_CLEANUP_SERVER_DRIVER_CONTEXT();
    }

    const char* const* GetInterfaceVersions() override { return k_InterfaceVersions; }
    void RunFrame() override {
        static uint32_t frames = 0;
        if (++frames % 180 == 0) {
            for (auto& d : devices_) {
                if (d->activated()) d->ReapplyType();
            }
            HideSourceRenderModels();
        }
    }
    bool ShouldBlockStandbyMode() override { return false; }
    void EnterStandby() override {}
    void LeaveStandby() override {}

private:
    void HideSourceRenderModels() {
        // The SlimeVR bridge keeps publishing human:// devices for our pose
        // source. They have valid render models, so VRChat draws both sets and
        // it becomes hard to see our proxies. Invalidate only their render model;
        // tracking and our bridge input are untouched. This is runtime-only and
        // does not change any SlimeVR setting.
        auto* props = VRProperties();
        if (!props) return;
        static std::mutex log_mutex;
        static std::set<std::string> reported;
        for (uint32_t idx = 0; idx < k_unMaxTrackedDeviceCount; ++idx) {
            const auto container = props->TrackedDeviceToPropertyContainer(idx);
            if (!container) continue;
            ETrackedPropertyError err = TrackedProp_Success;
            const std::string serial =
                props->GetStringProperty(container, Prop_SerialNumber_String, &err);
            if (err != TrackedProp_Success || serial.rfind("human://", 0) != 0) continue;
            err = TrackedProp_Success;
            const std::string current = props->GetStringProperty(
                container, Prop_RenderModelName_String, &err);
            if (err == TrackedProp_Success &&
                current == "fbtrelay_hidden_render_model") {
                continue;
            }
            const auto set_err = props->SetStringProperty(
                container, Prop_RenderModelName_String, "fbtrelay_hidden_render_model");
            std::lock_guard<std::mutex> lock(log_mutex);
            const std::string key = serial + ":" + std::to_string((int)set_err);
            if (reported.insert(key).second) {
                FileLog("hide source render model serial=%s err=%d",
                        serial.c_str(), (int)set_err);
            }
        }
    }

    void PipeLoop() {
        while (running_) {
            HANDLE pipe = CreateFileA(kPipeName, GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr);
            if (pipe == INVALID_HANDLE_VALUE) {
                const DWORD err = GetLastError();
                if (err != 2) FileLog("pipe open failed err=%lu", err);
                std::this_thread::sleep_for(std::chrono::milliseconds(500));
                continue;
            }
            FileLog("pipe connected");
            FrameHeader header{};
            uint32_t frames = 0;
            while (running_) {
                if (!ReadFull(pipe, &header, sizeof(header))) { FileLog("read header failed err=%lu", GetLastError()); break; }
                if (header.magic != kMagic || header.count != kTrackerCount) { FileLog("bad header magic=%08x count=%u", header.magic, header.count); continue; }
                std::array<TrackerView, kTrackerCount> views{};
                if (!ReadFull(pipe, views.data(), sizeof(TrackerView) * kTrackerCount)) { FileLog("read views failed err=%lu", GetLastError()); break; }
                for (const auto& view : views) {
                    if (view.index >= devices_.size()) continue;
                    HmdMatrix34_t mat{};
                    for (int r = 0; r < 3; ++r)
                        for (int c = 0; c < 4; ++c) mat.m[r][c] = view.m[r * 4 + c];
                    auto* device = devices_[view.index].get();
                    device->Update(mat, view.valid != 0);
                    if (device->activated()) {
                        driver_host_->TrackedDevicePoseUpdated(device->object_id(), device->GetPose(),
                                                               sizeof(DriverPose_t));
                    }
                }
                if (++frames % 300 == 0) FileLog("frames=%u", frames);
            }
            CloseHandle(pipe);
        }
    }

    std::vector<std::unique_ptr<TrackerDevice>> devices_;
    std::thread startup_thread_;
    std::atomic<bool> running_{false};
    IVRServerDriverHost* driver_host_ = nullptr;
};

Provider g_provider;

}  // namespace

extern "C" __declspec(dllexport) void* HmdDriverFactory(const char* pInterfaceName, int* pReturnCode) {
    if (strcmp(pInterfaceName, IServerTrackedDeviceProvider_Version) == 0) {
        return &g_provider;
    }
    if (pReturnCode) *pReturnCode = VRInitError_Init_InterfaceNotFound;
    return nullptr;
}
