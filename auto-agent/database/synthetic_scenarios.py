
"""
Curated fictional automotive engineering scenarios.

All scenarios are synthetic and intended solely
for capstone development and evaluation.
"""

from typing import NamedTuple


class Scenario(NamedTuple):

    component: str
    title: str
    description: str
    conditions: str
    root_cause: str
    corrective_action: str
    severity: str


SCENARIOS = {

    # ==========================================
    # ADAS - 15 CASES
    # ==========================================

    "ADAS": [

        Scenario(
            "AEBS",
            "Unexpected emergency braking",
            "Emergency braking occurs without "
            "a visible obstacle in the vehicle path.",
            "Highway driving during heavy rain",
            "Radar multipath reflection from "
            "roadside infrastructure",
            "Review sensor fusion confidence "
            "and false-positive rejection logic",
            "high"
        ),

        Scenario(
            "AEBS",
            "Delayed pedestrian braking response",
            "Braking response is delayed during "
            "a simulated pedestrian crossing.",
            "Urban road at dusk",
            "Delayed pedestrian track confirmation",
            "Evaluate detection latency and "
            "track confirmation logic",
            "critical"
        ),

        Scenario(
            "ACC",
            "Adaptive cruise control speed oscillation",
            "Vehicle speed oscillates while "
            "following a lead vehicle.",
            "Moderate highway traffic",
            "Unstable longitudinal controller tuning",
            "Review controller stability and "
            "validate revised calibration",
            "medium"
        ),

        Scenario(
            "ACC",
            "Incorrect lead vehicle selection",
            "Cruise control follows an object "
            "in an adjacent traffic lane.",
            "Curved multilane highway",
            "Incorrect lane association of radar tracks",
            "Evaluate lane association and "
            "target selection logic",
            "high"
        ),

        Scenario(
            "LDW",
            "False lane departure warning",
            "Lane departure warning activates "
            "while the vehicle remains in its lane.",
            "Road with faded lane markings",
            "Incorrect lane boundary estimation",
            "Review lane confidence thresholds",
            "medium"
        ),

        Scenario(
            "LKA",
            "Lane keeping steering oscillation",
            "Repeated steering corrections occur "
            "during lane keeping assistance.",
            "Straight highway at constant speed",
            "Excessive lateral controller gain",
            "Evaluate lateral control calibration",
            "high"
        ),

        Scenario(
            "BSD",
            "Missed blind spot detection",
            "A simulated adjacent vehicle is "
            "not detected in the blind spot.",
            "Multilane road during rain",
            "Reduced radar detection confidence",
            "Review radar coverage and "
            "environmental robustness",
            "high"
        ),

        Scenario(
            "BSD",
            "Persistent blind spot false alert",
            "Blind spot warning remains active "
            "without an adjacent vehicle.",
            "Driving beside metal guardrails",
            "Stationary infrastructure misclassification",
            "Evaluate stationary-object filtering",
            "medium"
        ),

        Scenario(
            "DMS",
            "Incorrect driver drowsiness alert",
            "Driver monitoring reports drowsiness "
            "during normal attentive driving.",
            "Night driving with spectacles",
            "Incorrect eyelid landmark estimation",
            "Review landmark confidence and "
            "temporal aggregation",
            "medium"
        ),

        Scenario(
            "DMS",
            "Driver monitoring camera unavailable",
            "Driver monitoring becomes unavailable "
            "during changing illumination.",
            "Entering a brightly illuminated tunnel exit",
            "Camera exposure adaptation delay",
            "Evaluate exposure recovery behavior",
            "high"
        ),

        Scenario(
            "TSR",
            "Incorrect speed limit recognition",
            "Traffic sign recognition displays "
            "an incorrect speed limit.",
            "Road with temporary construction signs",
            "Misclassification of temporary signage",
            "Review sign classification dataset coverage",
            "medium"
        ),

        Scenario(
            "Parking Assist",
            "Parking obstacle detection inconsistency",
            "Parking assistance intermittently "
            "fails to report a nearby obstacle.",
            "Low-speed parking near a narrow pole",
            "Weak ultrasonic return signal",
            "Evaluate sensor coverage and "
            "detection confidence",
            "high"
        ),

        Scenario(
            "Front Camera",
            "Front camera image degradation",
            "Camera perception confidence drops "
            "during direct sunlight exposure.",
            "Early morning driving toward sunlight",
            "Image saturation caused by glare",
            "Review high dynamic range performance",
            "medium"
        ),

        Scenario(
            "Sensor Fusion",
            "Radar camera object association mismatch",
            "Radar and camera detections are "
            "associated with different objects.",
            "Dense urban traffic",
            "Timestamp alignment inconsistency",
            "Evaluate synchronization and "
            "association validation",
            "high"
        ),

        Scenario(
            "ADAS ECU",
            "Intermittent ADAS availability loss",
            "Multiple assistance functions "
            "temporarily become unavailable.",
            "Extended driving at high ambient temperature",
            "Simulated ECU thermal resource limitation",
            "Review thermal and processing "
            "resource management",
            "high"
        )
    ],

    # ==========================================
    # BRAKING - 10 CASES
    # ==========================================

    "Braking": [

        Scenario(
            "ABS",
            "Intermittent ABS warning",
            "ABS warning appears intermittently "
            "during normal driving.",
            "Uneven road with repeated vibration",
            "Intermittent wheel-speed sensor connection",
            "Inspect sensor connection integrity",
            "high"
        ),

        Scenario(
            "ABS",
            "Low-speed ABS activation anomaly",
            "ABS activates unexpectedly during "
            "low-speed braking on a dry road.",
            "Approaching a parking entrance",
            "Wheel-speed signal dropout",
            "Review low-speed signal plausibility",
            "high"
        ),

        Scenario(
            "Brake Booster",
            "Increased brake pedal effort",
            "Driver requires increased pedal effort "
            "to achieve expected deceleration.",
            "Repeated braking in urban traffic",
            "Reduced simulated brake assistance",
            "Evaluate brake booster performance",
            "critical"
        ),

        Scenario(
            "Hydraulic Brake",
            "Brake pressure response delay",
            "Hydraulic pressure builds more slowly "
            "than expected during braking.",
            "Cold-start braking test",
            "Hydraulic response inconsistency",
            "Inspect hydraulic system response",
            "high"
        ),

        Scenario(
            "Brake Disc",
            "Brake judder during deceleration",
            "Steering and pedal vibration occur "
            "during moderate braking.",
            "Highway deceleration",
            "Simulated brake disc thickness variation",
            "Evaluate disc geometry and "
            "manufacturing variation",
            "medium"
        ),

        Scenario(
            "Brake Pad",
            "Brake squeal at low speed",
            "Audible squeal occurs during "
            "light brake application.",
            "Low-speed city driving",
            "Friction-induced vibration",
            "Review friction material and NVH behavior",
            "low"
        ),

        Scenario(
            "Regenerative Braking",
            "Regenerative braking transition jerk",
            "A noticeable jerk occurs during "
            "regenerative-to-friction braking transition.",
            "Electric vehicle urban deceleration",
            "Inconsistent brake torque blending",
            "Evaluate regenerative braking "
            "coordination logic",
            "medium"
        ),

        Scenario(
            "EPB",
            "Electronic parking brake release delay",
            "Parking brake release is delayed "
            "after a valid release request.",
            "Vehicle starting on an incline",
            "Actuator response latency",
            "Inspect actuator response and diagnostics",
            "medium"
        ),

        Scenario(
            "EBD",
            "Uneven braking force distribution",
            "Simulated braking force differs "
            "unexpectedly between axles.",
            "Loaded commercial vehicle braking",
            "Incorrect load estimation input",
            "Evaluate load estimation and "
            "brake distribution logic",
            "critical"
        ),

        Scenario(
            "Brake Assist",
            "Emergency brake assistance inconsistency",
            "Brake assistance response varies "
            "during repeated simulated emergency stops.",
            "Controlled proving-ground test",
            "Inconsistent pedal input interpretation",
            "Review brake assistance trigger validation",
            "high"
        )
    ],

    # ==========================================
    # STEERING - 5 CASES
    # ==========================================

    "Steering": [

        Scenario(
            "EPS",
            "Intermittent steering assistance loss",
            "Electric steering assistance "
            "temporarily becomes unavailable.",
            "Repeated low-speed steering maneuvers",
            "Simulated power supply interruption",
            "Evaluate EPS supply stability",
            "critical"
        ),

        Scenario(
            "EPS",
            "Uneven steering assistance",
            "Steering effort differs between "
            "left and right steering inputs.",
            "Low-speed parking maneuver",
            "Torque sensor offset",
            "Review torque sensor calibration",
            "high"
        ),

        Scenario(
            "Steering Angle Sensor",
            "Steering angle signal mismatch",
            "Reported steering angle differs "
            "from the simulated reference angle.",
            "Straight-line driving after alignment",
            "Sensor zero-point calibration error",
            "Validate steering angle calibration",
            "high"
        ),

        Scenario(
            "Steering Rack",
            "Steering rack knocking noise",
            "Knocking noise is observed during "
            "small steering direction changes.",
            "Low-speed uneven road",
            "Simulated mechanical clearance variation",
            "Inspect rack assembly tolerances",
            "medium"
        ),

        Scenario(
            "EPS ECU",
            "Steering assistance thermal reduction",
            "Steering assistance decreases "
            "during repeated maneuvering.",
            "High ambient temperature parking test",
            "Simulated thermal protection activation",
            "Review thermal operating envelope",
            "medium"
        )
    ],

    # ==========================================
    # EV BATTERY - 5 CASES
    # ==========================================

    "EV Battery": [

        Scenario(
            "BMS",
            "Battery state of charge estimation drift",
            "Displayed battery charge differs "
            "from simulated reference measurements.",
            "Repeated partial charging cycles",
            "Accumulated estimation error",
            "Evaluate state estimation calibration",
            "medium"
        ),

        Scenario(
            "Battery Pack",
            "Battery cell voltage imbalance",
            "Cell voltage variation increases "
            "during charging.",
            "Controlled charging cycle",
            "Simulated cell capacity variation",
            "Evaluate cell balancing performance",
            "high"
        ),

        Scenario(
            "Battery Temperature Sensor",
            "Battery temperature measurement mismatch",
            "Battery temperature readings differ "
            "from reference measurements.",
            "High ambient temperature test",
            "Simulated sensor offset",
            "Validate temperature sensor accuracy",
            "high"
        ),

        Scenario(
            "HV Contactor",
            "High-voltage contactor status mismatch",
            "Reported contactor state differs "
            "from simulated feedback.",
            "Vehicle startup sequence",
            "Contactor feedback signal inconsistency",
            "Evaluate contactor diagnostics",
            "critical"
        ),

        Scenario(
            "Charging System",
            "Intermittent charging interruption",
            "Charging stops unexpectedly "
            "during a controlled charging session.",
            "AC charging at moderate temperature",
            "Simulated communication interruption",
            "Review charging communication logs",
            "medium"
        )
    ],

    # ==========================================
    # THERMAL MANAGEMENT - 5 CASES
    # ==========================================

    "Thermal Management": [

        Scenario(
            "Cooling Pump",
            "Reduced coolant circulation",
            "Coolant flow is below the "
            "simulated expected operating range.",
            "Extended high-load driving",
            "Cooling pump performance degradation",
            "Evaluate pump flow characteristics",
            "high"
        ),

        Scenario(
            "Radiator Fan",
            "Delayed cooling fan activation",
            "Cooling fan activation occurs "
            "later than expected.",
            "Stationary vehicle at high temperature",
            "Temperature input interpretation delay",
            "Review cooling control response",
            "high"
        ),

        Scenario(
            "HVAC",
            "Inconsistent cabin cooling",
            "Cabin cooling performance varies "
            "during constant operating conditions.",
            "Hot-weather urban driving",
            "Simulated refrigerant flow variation",
            "Evaluate HVAC performance",
            "low"
        ),

        Scenario(
            "Thermostat",
            "Slow powertrain warm-up",
            "Powertrain temperature rises "
            "more slowly than expected.",
            "Cold-start driving cycle",
            "Simulated thermostat response variation",
            "Inspect thermal control behavior",
            "medium"
        ),

        Scenario(
            "Battery Cooling",
            "Uneven battery module cooling",
            "Simulated battery module temperatures "
            "show inconsistent cooling behavior.",
            "Extended charging operation",
            "Uneven coolant flow distribution",
            "Evaluate cooling circuit uniformity",
            "high"
        )
    ],

    # ==========================================
    # ELECTRICAL AND ELECTRONICS - 5 CASES
    # ==========================================

    "Electrical and Electronics": [

        Scenario(
            "CAN Network",
            "Intermittent CAN communication timeout",
            "Vehicle controllers intermittently "
            "report communication timeouts.",
            "Uneven-road durability test",
            "Simulated connector contact variation",
            "Inspect network connection integrity",
            "high"
        ),

        Scenario(
            "12V Battery",
            "Excessive parked vehicle battery drain",
            "Low-voltage battery charge decreases "
            "unexpectedly while parked.",
            "Extended parked vehicle condition",
            "Controller remains in an active state",
            "Review controller sleep-state behavior",
            "medium"
        ),

        Scenario(
            "Instrument Cluster",
            "Intermittent instrument display reset",
            "Instrument display temporarily resets "
            "during normal vehicle operation.",
            "Repeated vehicle electrical load changes",
            "Simulated supply voltage instability",
            "Evaluate display power supply robustness",
            "high"
        ),

        Scenario(
            "Body Control Module",
            "Delayed exterior lighting response",
            "Exterior lighting responds slowly "
            "to valid control requests.",
            "Repeated lighting operation",
            "Simulated controller scheduling delay",
            "Review body controller response timing",
            "medium"
        ),

        Scenario(
            "Infotainment",
            "Intermittent infotainment audio loss",
            "Audio output becomes unavailable "
            "during normal infotainment use.",
            "Extended multimedia playback",
            "Simulated audio service resource conflict",
            "Review audio service diagnostics",
            "low"
        )
    ],

    # ==========================================
    # POWERTRAIN - 5 CASES
    # ==========================================

    "Powertrain": [

        Scenario(
            "Engine Control",
            "Unstable engine idle speed",
            "Engine idle speed fluctuates "
            "during stationary operation.",
            "Cold-start idle condition",
            "Simulated air-fuel control variation",
            "Evaluate idle control calibration",
            "medium"
        ),

        Scenario(
            "Transmission",
            "Delayed transmission gear engagement",
            "Gear engagement occurs later "
            "than expected after a valid request.",
            "Low-temperature startup",
            "Simulated actuator response delay",
            "Evaluate transmission engagement timing",
            "high"
        ),

        Scenario(
            "Traction Motor",
            "Traction motor torque inconsistency",
            "Delivered motor torque differs "
            "from simulated requested torque.",
            "Electric vehicle acceleration test",
            "Simulated torque estimation error",
            "Review motor torque control validation",
            "high"
        ),

        Scenario(
            "Inverter",
            "Intermittent inverter power reduction",
            "Electric propulsion power decreases "
            "during sustained load operation.",
            "Extended uphill driving",
            "Simulated inverter thermal limitation",
            "Evaluate inverter thermal performance",
            "high"
        ),

        Scenario(
            "Driveline",
            "Driveline vibration during acceleration",
            "Vehicle vibration increases "
            "during moderate acceleration.",
            "Controlled acceleration test",
            "Simulated driveline alignment variation",
            "Evaluate driveline assembly tolerances",
            "medium"
        )
    ]
}
