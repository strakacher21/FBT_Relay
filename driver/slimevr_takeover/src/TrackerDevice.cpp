#include "TrackerDevice.hpp"
#include "FbtOffsets.hpp"
#include "FbtOverrides.hpp"
#include <cmath>

SlimeVRDriver::TrackerDevice::TrackerDevice(std::string serial, int device_id, TrackerRole tracker_role)
    : serial_(serial)
    , device_id_(device_id)
    , tracker_role_(tracker_role)
    , last_pose_(MakeDefaultPose())
    , last_pose_atomic_(MakeDefaultPose()) { }

std::string SlimeVRDriver::TrackerDevice::GetSerial() {
    return serial_;
}

void SlimeVRDriver::TrackerDevice::Update() {
    if (device_index_ == vr::k_unTrackedDeviceIndexInvalid)
        return;

    constexpr auto kPositionTimeout = std::chrono::milliseconds(1500);
    const auto now = std::chrono::steady_clock::now();
    if (has_position_ && !position_timed_out_ && now - last_position_ > kPositionTimeout) {
        // The tracker stopped sending positions (for example, its battery ran
        // out).  Mark it disconnected instead of keeping the last pose alive.
        position_timed_out_ = true;
        override_was_sent_ = false;
        vr::DriverPose_t pose = IVRDevice::MakeDefaultPose(false, false);
        pose.result = vr::TrackingResult_Running_OutOfRange;
        last_pose_ = pose;
        last_pose_atomic_ = pose;
        GetDriver()->GetDriverHost()->TrackedDevicePoseUpdated(device_index_, pose, sizeof(vr::DriverPose_t));
        logger_->Log("Tracker {} position timed out; marking disconnected", serial_);
    }

    if (override_was_sent_) {
        vr::HmdMatrix34_t unused{};
        bool valid = false;
        const int slot = FbtTakeover::RoleSlot(serial_);
        if (slot < 0 || !FbtTakeover::Overrides::Get().TryGet(slot, unused, valid)) {
            last_pose_atomic_ = last_pose_;
            GetDriver()->GetDriverHost()->TrackedDevicePoseUpdated(device_index_, last_pose_, sizeof(vr::DriverPose_t));
            override_was_sent_ = false;
        }
    }

    // Check if this device was asked to be identified
    auto& events = GetDriver()->GetOpenVREvents();
    for (const auto& event : events) {
        // Note here, event.trackedDeviceIndex does not necessarily equal device_index_, not sure why, but the component handle will match so we can just use that instead
        // if (event.trackedDeviceIndex == device_index_) {
        if (event.eventType == vr::EVREventType::VREvent_Input_HapticVibration) {
            if (event.data.hapticVibration.componentHandle == haptic_component_) {
                did_vibrate_ = true;
            }
        }
        //}
    }

    // Check if we need to keep vibrating
    if (did_vibrate_) {
        vibrate_anim_state_ += GetDriver()->GetLastFrameTime().count() / 1000.f;
        if (vibrate_anim_state_ > 1.0f) {
            did_vibrate_ = false;
            vibrate_anim_state_ = 0.0f;
        }
    }
}

void SlimeVRDriver::TrackerDevice::PositionMessage(messages::Position& position) {
    if (device_index_ == vr::k_unTrackedDeviceIndexInvalid)
        return;

    last_position_ = std::chrono::steady_clock::now();
    has_position_ = true;
    position_timed_out_ = false;

#ifdef _DEBUG
#define CHECK_CLASSIFICATION(D)                                                                    \
    if (auto classification = std::fpclassify((D)); classification == FP_NAN) {                    \
        logger_->Log("Uh oh! fpclassify(" #D ") returned FP_NAN for {}: {}, zeroing", D, serial_); \
        D = 0.0;                                                                                   \
    }
#else
#define CHECK_CLASSIFICATION(D)                                               \
    if (auto classification = std::fpclassify((D)); classification == FP_NAN) \
        D = 0.0;
#endif

    // Setup pose for this frame
    auto pose = last_pose_;
    // send the new position and rotation from the pipe to the tracker object
    if (position.has_x()) {
        pose.vecPosition[0] = position.x();
        pose.vecPosition[1] = position.y();
        pose.vecPosition[2] = position.z();
        CHECK_CLASSIFICATION(pose.vecPosition[0]);
        CHECK_CLASSIFICATION(pose.vecPosition[1]);
        CHECK_CLASSIFICATION(pose.vecPosition[2]);
    }

    pose.qRotation.w = position.qw();
    pose.qRotation.x = position.qx();
    pose.qRotation.y = position.qy();
    pose.qRotation.z = position.qz();
    CHECK_CLASSIFICATION(pose.qRotation.w);
    CHECK_CLASSIFICATION(pose.qRotation.x);
    CHECK_CLASSIFICATION(pose.qRotation.y);
    CHECK_CLASSIFICATION(pose.qRotation.z);

    if (position.has_x()) {
        FbtTakeover::Quat q{ pose.qRotation.w, pose.qRotation.x, pose.qRotation.y, pose.qRotation.z };
        double px = pose.vecPosition[0];
        double py = pose.vecPosition[1];
        double pz = pose.vecPosition[2];
        FbtTakeover::Offsets::Get().Apply(serial_, px, py, pz, q);
        pose.vecPosition[0] = static_cast<float>(px);
        pose.vecPosition[1] = static_cast<float>(py);
        pose.vecPosition[2] = static_cast<float>(pz);
        pose.qRotation.w = q.w;
        pose.qRotation.x = q.x;
        pose.qRotation.y = q.y;
        pose.qRotation.z = q.z;
    }

    if (position.has_vx()) {
        pose.vecVelocity[0] = position.vx();
        pose.vecVelocity[1] = position.vy();
        pose.vecVelocity[2] = position.vz();
        CHECK_CLASSIFICATION(pose.vecVelocity[0]);
        CHECK_CLASSIFICATION(pose.vecVelocity[1]);
        CHECK_CLASSIFICATION(pose.vecVelocity[2]);
    } else { // If velocity isn't being sent, don't keep stale values
        pose.vecVelocity[0] = 0.0f;
        pose.vecVelocity[1] = 0.0f;
        pose.vecVelocity[2] = 0.0f;
    }

    auto current_universe = GetDriver()->GetCurrentUniverse();
    if (current_universe.has_value()) {
        auto trans = current_universe.value();

        // TODO: set this once, somewhere?
        pose.vecWorldFromDriverTranslation[0] = -trans.translation.v[0];
        pose.vecWorldFromDriverTranslation[1] = -trans.translation.v[1];
        pose.vecWorldFromDriverTranslation[2] = -trans.translation.v[2];
        CHECK_CLASSIFICATION(pose.vecWorldFromDriverTranslation[0]);
        CHECK_CLASSIFICATION(pose.vecWorldFromDriverTranslation[1]);
        CHECK_CLASSIFICATION(pose.vecWorldFromDriverTranslation[2]);

        pose.qWorldFromDriverRotation.w = cos(trans.yaw / 2);
        pose.qWorldFromDriverRotation.x = 0.0;
        pose.qWorldFromDriverRotation.y = sin(trans.yaw / 2);
        pose.qWorldFromDriverRotation.z = 0.0;
        CHECK_CLASSIFICATION(pose.qWorldFromDriverRotation.w);
        CHECK_CLASSIFICATION(pose.qWorldFromDriverRotation.y);
    }

    pose.deviceIsConnected = true;
    pose.poseIsValid = true;
    pose.result = vr::ETrackingResult::TrackingResult_Running_OK;

    // Notify SteamVR that pose was updated
    last_pose_ = pose;
    SendPose(pose);
}

void SlimeVRDriver::TrackerDevice::SendPose(const vr::DriverPose_t& live_pose) {
    if (device_index_ == vr::k_unTrackedDeviceIndexInvalid) {
        return;
    }

    vr::HmdMatrix34_t mat{};
    bool valid = false;
    const int slot = FbtTakeover::RoleSlot(serial_);
    if (slot >= 0 && FbtTakeover::Overrides::Get().TryGet(slot, mat, valid)) {
        // Calibration override is supplied in raw tracking space, exactly like
        // the old fbtrelay:// proxy driver expected it.  Keep identity
        // world-from-driver transforms so SteamVR interprets the matrix in the
        // same space as the original SlimeVR driver's virtual trackers.
        if (!valid) {
            last_pose_ = IVRDevice::MakeDefaultPose(false, false);
            last_pose_.result = vr::TrackingResult_Running_OutOfRange;
        }
        vr::DriverPose_t pose = IVRDevice::MakeDefaultPose(valid, valid);
        pose.vecWorldFromDriverTranslation[0] = 0.0;
        pose.vecWorldFromDriverTranslation[1] = 0.0;
        pose.vecWorldFromDriverTranslation[2] = 0.0;
        pose.qWorldFromDriverRotation = { 1.0, 0.0, 0.0, 0.0 };
        pose.vecPosition[0] = mat.m[0][3];
        pose.vecPosition[1] = mat.m[1][3];
        pose.vecPosition[2] = mat.m[2][3];
        pose.qRotation = FbtTakeover::QuatFromMatrix34(mat);
        pose.result = valid ? vr::TrackingResult_Running_OK : vr::TrackingResult_Running_OutOfRange;
        pose.deviceIsConnected = valid;
        pose.poseIsValid = valid;
        override_was_sent_ = true;
        last_pose_atomic_ = pose;
        GetDriver()->GetDriverHost()->TrackedDevicePoseUpdated(device_index_, pose, sizeof(vr::DriverPose_t));
        return;
    }

    override_was_sent_ = false;
    last_pose_atomic_ = live_pose;
    GetDriver()->GetDriverHost()->TrackedDevicePoseUpdated(device_index_, live_pose, sizeof(vr::DriverPose_t));
}

void SlimeVRDriver::TrackerDevice::BatteryMessage(messages::Battery& battery) {
    if (this->device_index_ == vr::k_unTrackedDeviceIndexInvalid)
        return;

    // Get the properties handle
    auto props = GetDriver()->GetProperties()->TrackedDeviceToPropertyContainer(this->device_index_);

    vr::ETrackedPropertyError err;

    // Set that the tracker reports battery level in case it has not already been set to true
    // It's a given that the tracker supports reporting battery life because otherwise a BatteryMessage would not be received
    if (vr::VRProperties()->GetBoolProperty(props, vr::Prop_DeviceProvidesBatteryStatus_Bool, &err) != true) {
        vr::VRProperties()->SetBoolProperty(props, vr::Prop_DeviceProvidesBatteryStatus_Bool, true);
    }

    if (battery.is_charging()) {
        vr::VRProperties()->SetBoolProperty(props, vr::Prop_DeviceIsCharging_Bool, true);
    } else {
        vr::VRProperties()->SetBoolProperty(props, vr::Prop_DeviceIsCharging_Bool, false);
    }

    // Set the battery Level; 0 = 0%, 1 = 100%
    vr::VRProperties()->SetFloatProperty(props, vr::Prop_DeviceBatteryPercentage_Float, battery.battery_level());
}

void SlimeVRDriver::TrackerDevice::StatusMessage(messages::TrackerStatus& status) {
    if (device_index_ == vr::k_unTrackedDeviceIndexInvalid)
        return;

    vr::DriverPose_t pose = last_pose_;
    switch (status.status()) {
    case messages::TrackerStatus_Status_OK:
        has_position_ = true;
        position_timed_out_ = false;
        last_position_ = std::chrono::steady_clock::now();
        pose.deviceIsConnected = true;
        pose.poseIsValid = true;
        pose.result = vr::TrackingResult_Running_OK;
        break;
    case messages::TrackerStatus_Status_DISCONNECTED:
        has_position_ = false;
        position_timed_out_ = true;
        pose.deviceIsConnected = false;
        pose.poseIsValid = false;
        pose.result = vr::TrackingResult_Running_OutOfRange;
        break;
    case messages::TrackerStatus_Status_ERROR:
    case messages::TrackerStatus_Status_BUSY:
    default:
        pose.deviceIsConnected = true;
        pose.poseIsValid = false;
        pose.result = vr::TrackingResult_Running_OutOfRange;
        break;
    }

    // TODO: send position/rotation of 0 instead of last pose?

    last_pose_ = pose;
    SendPose(pose);
}

DeviceType SlimeVRDriver::TrackerDevice::GetDeviceType() {
    return DeviceType::TRACKER;
}

vr::TrackedDeviceIndex_t SlimeVRDriver::TrackerDevice::GetDeviceIndex() {
    return device_index_;
}

vr::EVRInitError SlimeVRDriver::TrackerDevice::Activate(uint32_t unObjectId) {
    device_index_ = unObjectId;

    logger_->Log("Activating tracker {}", serial_);

    auto props = GetDriver()->GetProperties()->TrackedDeviceToPropertyContainer(device_index_);

    GetDriver()->GetProperties()->SetStringProperty(props, vr::Prop_ManufacturerName_String, "SlimeVR");
    GetDriver()->GetProperties()->SetStringProperty(props, vr::Prop_ModelNumber_String, "SlimeVR Virtual Tracker");

    // Use the SlimeVR tracker model, converted to SteamVR's OBJ/MTL/PNG form
    // and installed into SlimeVR's resources/rendermodels/slimevr_tracker.
    GetDriver()->GetProperties()->SetStringProperty(props, vr::Prop_RenderModelName_String, "{slimevr}/rendermodels/slimevr_tracker");

    // Some device properties will be derived at runtime by SteamVR
    // using the profile, such as the device class and controller type
    bool emulate_vives = vr::VRSettings()->GetBool("driver_slimevr", "emulateVives");
    std::string input_profile_path = emulate_vives ? "{htc}/input/vive_tracker_profile.json" : "{slimevr}/input/slimevr_tracker_profile.json";
    GetDriver()->GetProperties()->SetStringProperty(props, vr::Prop_InputProfilePath_String, input_profile_path.c_str());

    // Doesn't apply until restart of SteamVR
    auto role = GetViveRole(tracker_role_);
    if (role != "") {
        vr::VRSettings()->SetString(vr::k_pch_Trackers_Section, ("/devices/slimevr/" + serial_).c_str(), role.c_str());
    }

    return vr::EVRInitError::VRInitError_None;
}

void SlimeVRDriver::TrackerDevice::Deactivate() {
    device_index_ = vr::k_unTrackedDeviceIndexInvalid;
}

void SlimeVRDriver::TrackerDevice::EnterStandby() {
}

void* SlimeVRDriver::TrackerDevice::GetComponent(const char* pchComponentNameAndVersion) {
    return nullptr;
}

void SlimeVRDriver::TrackerDevice::DebugRequest(const char* pchRequest, char* pchResponseBuffer, uint32_t unResponseBufferSize) {
    if (unResponseBufferSize >= 1) {
        pchResponseBuffer[0] = 0;
    }
}

vr::DriverPose_t SlimeVRDriver::TrackerDevice::GetPose() {
    return last_pose_atomic_;
}

int SlimeVRDriver::TrackerDevice::GetDeviceId() {
    return device_id_;
}

void SlimeVRDriver::TrackerDevice::SetDeviceId(int device_id) {
    device_id_ = device_id;
}
