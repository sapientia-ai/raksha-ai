
"""
Curated synthetic automotive engineering scenarios.

All observations, root causes and corrective actions
are fictional. They do not represent actual OEM
investigations or validated engineering solutions.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:

    system: str
    component: str
    title: str
    observation: str
    conditions: str
    severity: str
    cause: str
    action: str


SCENARIOS = [

    # ======================================
    # ADAS — 15 CASES
    # ======================================

    Scenario(
        "ADAS", "AEBS",
        "Unexpected emergency braking",
        "Automatic braking activates without an "
        "obstacle in the predicted vehicle path.",
        "Highway driving during heavy rain",
        "high",
        "Radar reflection from roadside infrastructure",
        "Review radar and camera fusion confidence"
    ),

    Scenario(
        "ADAS", "AEBS",
        "Delayed pedestrian braking response",
        "Emergency braking begins later than expected "
        "during a simulated pedestrian crossing.",
        "Urban road at dusk",
        "critical",
        "Delayed pedestrian track confirmation",
        "Review perception and braking trigger timing"
    ),

    Scenario(
        "ADAS", "AEBS",
        "Missed stationary vehicle detection",
        "The system fails to recognize a stationary "
        "target during a controlled test.",
        "Straight road with stationary test target",
        "critical",
        "Stationary object filtering configuration",
        "Review stationary target classification"
    ),

    Scenario(
        "ADAS", "ACC",
        "Adaptive cruise control speed oscillation",
        "Vehicle speed repeatedly increases and "
        "decreases while following a stable lead target.",
        "Highway following at constant target speed",
        "medium",
        "Longitudinal controller gain mismatch",
        "Review controller calibration"
    ),

    Scenario(
        "ADAS", "ACC",
        "Incorrect cut-in vehicle response",
        "Following distance decreases unexpectedly "
        "after a vehicle enters the host lane.",
        "Dense highway traffic",
        "high",
        "Delayed target association during cut-in",
        "Review target tracking transition logic"
    ),

    Scenario(
        "ADAS", "Lane Keeping Assist",
        "Unintended steering intervention",
        "Lane assistance applies steering correction "
        "toward an incorrect lane boundary.",
        "Road construction with temporary markings",
        "high",
        "Incorrect lane boundary association",
        "Review lane confidence and disengagement logic"
    ),

    Scenario(
        "ADAS", "Lane Departure Warning",
        "False lane departure warning",
        "Repeated departure warnings occur while "
        "the vehicle remains inside its lane.",
        "Curved road with faded markings",
        "medium",
        "Unstable lane geometry estimation",
        "Review lane tracking temporal consistency"
    ),

    Scenario(
        "ADAS", "Blind Spot Detection",
        "Missed adjacent motorcycle detection",
        "The blind spot indicator does not activate "
        "for an adjacent motorcycle test target.",
        "Urban multilane road",
        "high",
        "Low confidence in narrow object tracks",
        "Review motorcycle detection coverage"
    ),

    Scenario(
        "ADAS", "Parking Assist",
        "False parking obstacle alert",
        "Parking assistance reports an obstacle "
        "in an otherwise clear test area.",
        "Low-speed parking on wet pavement",
        "low",
        "Ultrasonic multipath reflection",
        "Review ultrasonic signal filtering"
    ),

    Scenario(
        "ADAS", "Driver Monitoring",
        "False driver distraction warning",
        "The system reports distraction while "
        "the driver is looking toward the road.",
        "Daytime driving with reflective glasses",
        "medium",
        "Unstable eye landmark estimation",
        "Review gaze confidence estimation"
    ),

    Scenario(
        "ADAS", "Driver Monitoring",
        "Missed driver drowsiness indication",
        "The monitoring system does not identify "
        "a simulated prolonged eye closure event.",
        "Nighttime controlled simulator test",
        "high",
        "Reduced infrared image quality",
        "Review eye closure detection robustness"
    ),

    Scenario(
        "ADAS", "Traffic Sign Recognition",
        "Incorrect speed limit recognition",
        "The displayed speed limit differs from "
        "the sign presented in the test scene.",
        "Road with partially occluded signs",
        "medium",
        "Incorrect sign classification",
        "Review sign recognition training coverage"
    ),

    Scenario(
        "ADAS", "Front Camera",
        "Intermittent camera availability",
        "Front camera data becomes temporarily "
        "unavailable during repeated test cycles.",
        "High ambient temperature",
        "high",
        "Camera interface thermal instability",
        "Review camera thermal and interface diagnostics"
    ),

    Scenario(
        "ADAS", "Radar",
        "Unstable radar object tracking",
        "Tracked object position fluctuates "
        "despite a stable reference target.",
        "Roadside metallic barriers",
        "medium",
        "Multipath-induced radar detections",
        "Review radar tracking consistency"
    ),

    Scenario(
        "ADAS", "Sensor Fusion",
        "Duplicate fused object tracks",
        "One physical test target is represented "
        "by multiple fused object tracks.",
        "Complex intersection scenario",
        "medium",
        "Incorrect cross-sensor data association",
        "Review object association logic"
    ),

    # ======================================
    # BRAKING — 10 CASES
    # ======================================

    Scenario(
        "Braking", "Service Brake",
        "Increased stopping distance",
        "Measured stopping distance increases "
        "during repeated controlled braking tests.",
        "Repeated high-load braking",
        "critical",
        "Temperature-dependent friction degradation",
        "Review friction material and thermal performance"
    ),

    Scenario(
        "Braking", "ABS",
        "Unexpected wheel lock during ABS operation",
        "A wheel remains locked longer than expected "
        "during a low-friction braking test.",
        "Wet low-friction test surface",
        "critical",
        "Incorrect wheel slip estimation",
        "Review wheel speed processing and ABS control"
    ),

    Scenario(
        "Braking", "ABS",
        "False ABS activation at low speed",
        "Brake pedal pulsation occurs during "
        "normal low-speed braking.",
        "Dry road approaching a stop",
        "medium",
        "Wheel speed signal dropout",
        "Review wheel speed sensor diagnostics"
    ),

    Scenario(
        "Braking", "Brake Booster",
        "Increased brake pedal effort",
        "Driver pedal effort increases after "
        "several repeated brake applications.",
        "Repeated stationary brake applications",
        "high",
        "Reduced brake assist availability",
        "Review booster pressure retention"
    ),

    Scenario(
        "Braking", "Parking Brake",
        "Insufficient parking brake holding force",
        "The test vehicle moves after parking "
        "brake application on a controlled gradient.",
        "Inclined parking test surface",
        "critical",
        "Insufficient actuator clamping force",
        "Review actuator force and holding performance"
    ),

    Scenario(
        "Braking", "Brake Hydraulic System",
        "Brake hydraulic pressure decay",
        "Measured hydraulic pressure decreases "
        "during a constant pedal force test.",
        "Stationary hydraulic pressure test",
        "critical",
        "Internal hydraulic seal leakage",
        "Inspect hydraulic sealing performance"
    ),

    Scenario(
        "Braking", "Regenerative Braking",
        "Inconsistent regenerative brake transition",
        "Vehicle deceleration changes abruptly "
        "during the regenerative braking transition.",
        "Battery near high state of charge",
        "high",
        "Brake blending torque mismatch",
        "Review regenerative and friction brake coordination"
    ),

    Scenario(
        "Braking", "Secondary Braking",
        "Reduced secondary braking performance",
        "Deceleration is lower than the expected "
        "test target under a simulated primary fault.",
        "Controlled primary braking fault simulation",
        "critical",
        "Reduced backup braking pressure",
        "Review secondary braking system availability"
    ),

    Scenario(
        "Braking", "Brake Disc",
        "Brake judder during deceleration",
        "Steering and pedal vibration occur "
        "during repeated moderate braking.",
        "Moderate-speed braking on dry road",
        "medium",
        "Brake disc thickness variation",
        "Review disc dimensional uniformity"
    ),

    Scenario(
        "Braking", "Brake Warning System",
        "Delayed brake fault warning",
        "The brake warning indicator appears "
        "later than expected after a simulated fault.",
        "Controlled brake sensor fault injection",
        "high",
        "Excessive diagnostic confirmation delay",
        "Review warning activation timing"
    ),

    # ======================================
    # STEERING — 5 CASES
    # ======================================

    Scenario(
        "Steering", "Electric Power Steering",
        "Intermittent steering assist loss",
        "Steering assistance temporarily decreases "
        "during repeated low-speed maneuvers.",
        "Parking maneuvers at high temperature",
        "high",
        "Steering motor thermal protection activation",
        "Review thermal limits and assist availability"
    ),

    Scenario(
        "Steering", "Torque Sensor",
        "Steering torque signal offset",
        "Measured steering torque differs from "
        "the reference value at neutral position.",
        "Stationary calibration test",
        "high",
        "Torque sensor calibration drift",
        "Review torque sensor offset calibration"
    ),

    Scenario(
        "Steering", "Steering Rack",
        "Excessive steering free play",
        "Steering wheel movement produces delayed "
        "road wheel response during inspection.",
        "Low-speed steering inspection",
        "high",
        "Excessive mechanical clearance",
        "Inspect rack and linkage tolerances"
    ),

    Scenario(
        "Steering", "Steering Angle Sensor",
        "Incorrect steering angle indication",
        "Reported steering angle differs from "
        "the reference measurement after startup.",
        "Ignition restart and straight wheel position",
        "medium",
        "Incorrect zero-position initialization",
        "Review sensor initialization procedure"
    ),

    Scenario(
        "Steering", "Electric Power Steering",
        "Steering vibration at low speed",
        "Periodic steering wheel vibration occurs "
        "during slow steering maneuvers.",
        "Low-speed parking on dry pavement",
        "medium",
        "Motor torque ripple",
        "Review motor control calibration"
    ),

    # ======================================
    # EV BATTERY — 5 CASES
    # ======================================

    Scenario(
        "EV Battery", "Battery Management System",
        "Unexpected state of charge reduction",
        "Displayed battery charge decreases "
        "abruptly during a steady load test.",
        "Moderate load at low temperature",
        "medium",
        "State of charge estimation mismatch",
        "Review battery estimation model"
    ),

    Scenario(
        "EV Battery", "Cell Monitoring",
        "Excessive battery cell voltage imbalance",
        "Cell voltage differences increase "
        "during repeated charging cycles.",
        "Repeated controlled charging",
        "high",
        "Reduced cell balancing effectiveness",
        "Review cell balancing diagnostics"
    ),

    Scenario(
        "EV Battery", "Battery Temperature Sensor",
        "Inconsistent battery temperature readings",
        "Temperature channels report inconsistent "
        "values under stable test conditions.",
        "Controlled thermal chamber test",
        "high",
        "Temperature sensor calibration deviation",
        "Review sensor calibration and plausibility checks"
    ),

    Scenario(
        "EV Battery", "High Voltage Isolation",
        "Intermittent isolation fault indication",
        "An isolation warning appears intermittently "
        "during environmental testing.",
        "Controlled high-humidity test",
        "critical",
        "Moisture-related insulation degradation",
        "Perform qualified insulation investigation"
    ),

    Scenario(
        "EV Battery", "Charging Control",
        "Unexpected charging interruption",
        "The charging session terminates before "
        "the requested charge target is reached.",
        "Controlled charging compatibility test",
        "medium",
        "Charging communication timeout",
        "Review charging protocol diagnostics"
    ),

    # ======================================
    # THERMAL MANAGEMENT — 5 CASES
    # ======================================

    Scenario(
        "Thermal Management", "Coolant Pump",
        "Reduced coolant circulation",
        "Measured coolant flow decreases "
        "under a sustained thermal load.",
        "High-load thermal chamber test",
        "high",
        "Reduced coolant pump performance",
        "Review pump flow and pressure characteristics"
    ),

    Scenario(
        "Thermal Management", "Radiator Fan",
        "Delayed cooling fan activation",
        "Cooling fan activation occurs later "
        "than the expected test threshold.",
        "Stationary high-temperature test",
        "high",
        "Fan control threshold mismatch",
        "Review thermal control calibration"
    ),

    Scenario(
        "Thermal Management", "Battery Cooling",
        "Uneven battery module temperature",
        "Temperature differences between modules "
        "increase during sustained operation.",
        "Controlled sustained electrical load",
        "high",
        "Nonuniform coolant flow distribution",
        "Review cooling circuit flow balance"
    ),

    Scenario(
        "Thermal Management", "HVAC",
        "Insufficient cabin cooling",
        "Cabin temperature remains above the "
        "requested target during testing.",
        "High ambient temperature",
        "low",
        "Reduced HVAC heat exchange efficiency",
        "Review HVAC thermal performance"
    ),

    Scenario(
        "Thermal Management", "Coolant Temperature Sensor",
        "Intermittent coolant temperature spike",
        "Reported coolant temperature increases "
        "briefly without a matching reference change.",
        "Vibration and thermal cycling test",
        "medium",
        "Intermittent sensor connection",
        "Review sensor wiring and signal plausibility"
    ),

    # ======================================
    # ELECTRICAL AND ELECTRONICS — 5 CASES
    # ======================================

    Scenario(
        "Electrical and Electronics", "CAN Network",
        "Intermittent CAN communication loss",
        "Multiple control units report temporary "
        "communication interruptions.",
        "Controlled network load test",
        "high",
        "Network termination inconsistency",
        "Review network integrity and termination"
    ),

    Scenario(
        "Electrical and Electronics", "ECU",
        "Unexpected electronic control unit reset",
        "A control unit restarts during "
        "a controlled electrical transient test.",
        "Electrical transient testing",
        "high",
        "Insufficient power supply stability",
        "Review ECU power supply robustness"
    ),

    Scenario(
        "Electrical and Electronics", "12V Battery",
        "Excessive standby battery drain",
        "Auxiliary battery charge decreases "
        "during an extended parked period.",
        "Overnight parked vehicle test",
        "medium",
        "Control unit sleep mode failure",
        "Review network sleep and wake behavior"
    ),

    Scenario(
        "Electrical and Electronics", "Instrument Cluster",
        "Intermittent display blanking",
        "Instrument information temporarily "
        "disappears during a startup cycle.",
        "Repeated ignition cycling",
        "high",
        "Display initialization timing mismatch",
        "Review startup sequencing"
    ),

    Scenario(
        "Electrical and Electronics", "Wiring Harness",
        "Intermittent connector signal loss",
        "A monitored signal drops out during "
        "controlled vibration testing.",
        "Harness vibration test",
        "medium",
        "Connector contact instability",
        "Review connector retention and contact integrity"
    ),

    # ======================================
    # POWERTRAIN — 5 CASES
    # ======================================

    Scenario(
        "Powertrain", "Engine Control",
        "Unstable engine idle speed",
        "Engine speed fluctuates repeatedly "
        "under stable idle test conditions.",
        "Warm engine idle test",
        "medium",
        "Airflow estimation mismatch",
        "Review idle control calibration"
    ),

    Scenario(
        "Powertrain", "Transmission",
        "Harsh gear shift response",
        "An abrupt torque transition occurs "
        "during a controlled gear change.",
        "Moderate acceleration test",
        "medium",
        "Shift torque coordination mismatch",
        "Review transmission torque coordination"
    ),

    Scenario(
        "Powertrain", "Traction Motor",
        "Unexpected traction torque reduction",
        "Delivered motor torque decreases "
        "during a sustained load test.",
        "High-load electric drive test",
        "high",
        "Motor thermal derating activation",
        "Review thermal derating behavior"
    ),

    Scenario(
        "Powertrain", "Inverter",
        "Intermittent inverter fault indication",
        "The inverter reports a temporary "
        "fault during repeated load transitions.",
        "Controlled electrical load cycling",
        "high",
        "Transient current measurement deviation",
        "Review current sensing diagnostics"
    ),

    Scenario(
        "Powertrain", "Accelerator Pedal Sensor",
        "Accelerator signal plausibility fault",
        "Redundant accelerator signals disagree "
        "during a controlled pedal sweep.",
        "Stationary pedal characterization test",
        "critical",
        "Redundant sensor signal deviation",
        "Review accelerator signal plausibility monitoring"
    )
]
