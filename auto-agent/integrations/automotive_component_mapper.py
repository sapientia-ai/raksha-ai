
"""
Domain-aware automotive component aliases.

Mappings are retrieval aids, not verified
component equivalences or root-cause findings.
"""

import re
import unicodedata


MAPPER_VERSION = "1.0.0"


COMPONENT_GROUPS = {

    "AEBS": {

        "aliases": [

            "aeb",

            "aebs",

            "automatic emergency braking",

            "advanced emergency braking system",

            "autonomous emergency braking",

            "forward collision avoidance"
        ],

        "component_terms": [

            "forward collision avoidance",

            "automatic emergency braking"
        ],

        "symptom_terms": [

            "automatic emergency braking",

            "unexpected braking",

            "phantom braking",

            "false braking",

            "sudden braking",

            "emergency braking"
        ]
    },

    "ABS": {

        "aliases": [

            "abs",

            "anti lock braking",

            "antilock braking"
        ],

        "component_terms": [

            "antilock",

            "anti lock"
        ],

        "symptom_terms": [

            "abs",

            "antilock",

            "anti lock"
        ]
    },

    "ADAS": {

        "aliases": [

            "adas",

            "advanced driver assistance systems",

            "driver assistance"
        ],

        "component_terms": [

            "forward collision avoidance",

            "lane departure",

            "back over prevention",

            "blind spot detection",

            "adaptive cruise control"
        ],

        "symptom_terms": [

            "adas",

            "lane keeping",

            "blind spot",

            "emergency braking",

            "adaptive cruise control"
        ]
    },

    "Braking": {

        "aliases": [

            "brake",

            "brakes",

            "braking",

            "braking system",

            "service brakes"
        ],

        "component_terms": [

            "service brakes",

            "parking brake",

            "electronic stability control"
        ],

        "symptom_terms": [

            "brake",

            "brakes",

            "braking",

            "brake pedal"
        ]
    },

    "Steering": {

        "aliases": [

            "steering",

            "eps",

            "electric power steering"
        ],

        "component_terms": [

            "steering"
        ],

        "symptom_terms": [

            "steering assistance",

            "power steering",

            "steering wheel",

            "eps"
        ]
    },

    "ACC": {

        "aliases": [

            "acc",

            "adaptive cruise control"
        ],

        "component_terms": [

            "adaptive cruise control"
        ],

        "symptom_terms": [

            "adaptive cruise control",

            "adaptive cruise",

            "acc"
        ]
    },

    "EV Battery": {

        "aliases": [

            "ev battery",

            "bms",

            "battery management system",

            "traction battery",

            "high voltage battery"
        ],

        "component_terms": [

            "high voltage battery",

            "traction battery",

            "propulsion battery"
        ],

        "symptom_terms": [

            "battery management system",

            "traction battery",

            "high voltage battery",

            "battery cell",

            "bms"
        ]
    }
}


def normalize_search_text(text):

    if not text:

        return ""

    text = unicodedata.normalize(
        "NFKC",
        text
    ).casefold()

    text = re.sub(
        r"[\W_]+",
        " ",
        text
    )

    return " ".join(text.split())


def contains_phrase(text, phrase):

    normalized_text = normalize_search_text(
        text
    )

    normalized_phrase = normalize_search_text(
        phrase
    )

    if not normalized_phrase:

        return False

    return (

        f" {normalized_phrase} "

        in f" {normalized_text} "
    )


def resolve_component(component):

    if not component:

        return None

    normalized = normalize_search_text(
        component
    )

    for group, configuration in (
        COMPONENT_GROUPS.items()
    ):

        aliases = [

            group,

            *configuration["aliases"]
        ]

        if normalized in {

            normalize_search_text(alias)

            for alias in aliases
        }:

            return {

                "group": group,

                "component_terms": (
                    configuration["component_terms"]
                ),

                "symptom_terms": (
                    configuration["symptom_terms"]
                ),

                "mapping_type": "domain_alias"
            }

    return {

        "group": component,

        "component_terms": [component],

        "symptom_terms": [],

        "mapping_type": "literal"
    }
