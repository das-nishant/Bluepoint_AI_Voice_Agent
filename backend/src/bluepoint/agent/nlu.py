"""Lightweight rule/regex NLU intent and slot extraction for voice simulation turns."""

import re

from bluepoint.schemas import BudgetRange, PropertyRead

OPT_OUT_RE = re.compile(
    r"\b(stop calling|do not call|don'?t call|opt out|remove my number|take me off|never call)\b",
    re.IGNORECASE,
)
WRONG_NUMBER_RE = re.compile(
    r"\b(wrong number|wrong person|nobody by that name|no one by that name|don'?t know who that is|"
    r"you dialed the wrong|you have the wrong|i(?:'m| am) not (?!interested\b|sure\b|available\b|ready\b|buying\b|calling\b)[a-z]+)\b",
    re.IGNORECASE,
)
NOT_INTERESTED_RE = re.compile(
    r"\b(not interested|no thanks|no thank you|bought elsewhere|already purchased|drop it|skip this)\b",
    re.IGNORECASE,
)
DISCOUNT_RE = re.compile(
    r"\b(discount|waiver|negotiate|reduce|best price|lower the price|offer|deal|expensive|too high|overpriced|costly|cheaper)\b",
    re.IGNORECASE,
)
POSSESSION_RE = re.compile(r"\b(possession|handover|when will it be ready|completion|delivery date)\b", re.IGNORECASE)
LEGAL_RE = re.compile(r"\b(rera|legal|title|registration|approval|clear title|oc|cc)\b", re.IGNORECASE)
AVAILABILITY_RE = re.compile(r"\b(available|availability|how many units|inventory|left|vacant)\b", re.IGNORECASE)
AMENITIES_RE = re.compile(r"\b(amenities|pool|gym|clubhouse|parking|metro|facilities|terrace)\b", re.IGNORECASE)
PRICE_ASK_RE = re.compile(r"\b(price|cost|pricing|how much|rate|starting from)\b", re.IGNORECASE)
VISIT_DECLINE_RE = re.compile(
    r"\b(no|not|don'?t|do not|cancel|decline|skip)\b.*?\b(site\s*visit|visit)\b",
    re.IGNORECASE,
)
VISIT_AGREE_RE = re.compile(
    r"\b(yes.*visit|book.*visit|schedule.*visit|site visit|visit this weekend|saturday|sunday|come visit|sure.*visit)\b",
    re.IGNORECASE,
)
FOLLOWUP_DECLINE_RE = re.compile(
    r"\b(no|not|don'?t|do not|cancel|decline|skip)\b.*?\b(callback|call back|follow[- ]?up)\b",
    re.IGNORECASE,
)
FOLLOWUP_AGREE_RE = re.compile(
    r"\b(call me|callback|follow up|follow-up|call back|specialist call|have someone call|tomorrow|friday|evening|call later)\b",
    re.IGNORECASE,
)
HUMAN_ASK_RE = re.compile(r"\b(human|representative|sales person|salesperson|manager|agent|speak to someone)\b", re.IGNORECASE)
BUSY_OR_RUDE_RE = re.compile(
    r"\b(stop pitching|too many questions|get to the point|annoying|wasting my time|cut the pitch|just answer)\b",
    re.IGNORECASE,
)
BUSY_STALL_RE = re.compile(
    r"\b(busy|in a meeting|driving|can'?t talk now|not a good time|bad time)\b",
    re.IGNORECASE,
)
FAMILY_STALL_RE = re.compile(
    r"\b(discuss with|ask my|check with|think about it|get back to you|decide later|need time)\b",
    re.IGNORECASE,
)
ASR_NOISE_RE = re.compile(r"(\[inaudible\]|\[unclear\]|\.\.\.|garbled|static|can you repeat)", re.IGNORECASE)
LANG_SWITCH_RE = re.compile(
    r"\b(hindi|bengali|bangla|mein baat|samajh|bolun|kya hai|kitna|bataiye|ekta)\b",
    re.IGNORECASE,
)

COMMON_HUBS = [
    "New Town",
    "Salt Lake",
    "Rajarhat",
    "South Kolkata",
    "Kolkata",
    "Whitefield",
    "Indiranagar",
    "Sarjapur",
    "Bengaluru",
    "Baner",
    "Wakad",
    "Pune",
    "Hyderabad",
    "Gachibowli",
    "Mumbai",
    "Thane",
    "Gurugram",
    "Noida",
]


def _unit_multiplier(unit: str) -> int:
    return 10_000_000 if unit.lower().startswith("c") else 100_000


def extract_budget(text: str) -> BudgetRange | None:
    """Parse explicit INR amounts and shared-unit ranges (e.g. '65 to 80 lakh')."""
    lower = text.lower().replace(",", "")
    amounts: list[int] = []

    range_re = re.compile(r"(\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(\d+(?:\.\d+)?)\s*(crore|crores|cr|lakh|lakhs|lac|lacs|l)\b")
    for match in range_re.finditer(lower):
        mult = _unit_multiplier(match.group(3))
        amounts.append(int(float(match.group(1)) * mult))
        amounts.append(int(float(match.group(2)) * mult))

    if not amounts:
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(crore|crores|cr)\b", lower):
            amounts.append(int(float(match.group(1)) * 10_000_000))
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|l)\b", lower):
            amounts.append(int(float(match.group(1)) * 100_000))

    if not amounts:
        return None
    if len(amounts) == 1:
        return BudgetRange(min=None, max=amounts[0], currency="INR")
    return BudgetRange(min=min(amounts), max=max(amounts), currency="INR")


def extract_config(text: str) -> str | None:
    """Extract BHK configuration or row house layout."""
    match = re.search(r"\b([1-5])\s*bhk\b", text, re.IGNORECASE)
    if match:
        return f"{match.group(1)} BHK"
    if re.search(r"\brow\s*house\b", text, re.IGNORECASE):
        return "4 BHK"
    return None


def extract_timeline(text: str) -> str | None:
    """Extract buying timeline phrase."""
    lower = text.lower()
    if match := re.search(r"\bwithin\s+\d+\s+(?:month|months|week|weeks|year|years)\b", lower):
        return match.group(0).capitalize()
    if "immediate" in lower or "this month" in lower or "right away" in lower:
        return "Immediate (within 1 month)"
    if "6 month" in lower or "six month" in lower:
        return "Within 6 months"
    if "next year" in lower or "12 month" in lower:
        return "6-12 months"
    return None


def extract_location(text: str, prop: PropertyRead) -> str | None:
    """Extract location prioritizing active property tokens over common real-estate hubs."""
    lower = text.lower()
    dynamic_tokens = [prop.city] + [part.strip() for part in prop.location.split(",") if len(part.strip()) >= 3]
    for loc in [*dynamic_tokens, *COMMON_HUBS]:
        if loc and loc.lower() in lower:
            return loc
    return None
