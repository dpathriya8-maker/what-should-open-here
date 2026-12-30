"""Checks that do not depend on any AI: what we have no data for, and whether a text invents numbers."""
import re

# topic: (words that show the question is about it, what we say)
NO_DATA = {
    "success": (r"\b(succe\w*|surviv\w*|guarantee\w*|chances?|probabilit\w*|will (it|my|this|a) \w*\s*(work|fail|run|do well|earn)|fail\w*|safe bet|sure shot)\b",
                "how likely a shop is to do well. The map does not record which shops closed, so nobody can work that out from it"),
    "rent": (r"\b(rents?|rental|lease|property price|per sq|deposit)\b", "rents. Ask two or three local brokers for the exact lane"),
    "earnings": (r"\b(earn\w*|revenue|turnover|sales|profits?|income of shop|how much (do|does|can|will)\b.*\b(make|earn))\b",
                 "what shops earn"),
    "people": (r"\b(footfall|foot fall|how many (people|customers)|crowd|population|incomes?|salar\w+|rich|poor|spending power)\b",
               "how many people walk past, how many live there or what they earn. Count people yourself at 6-8 pm"),
    "persons": (r"\b(owners?|owned by|who (runs|owns)|phone number|contact (number|details)|landlord|resident'?s? name|religion|caste|community lives)\b",
                "individual people. This app is about areas, never about owners or residents"),
    "law": (r"\b(licen[cs]es?|fssai|permits?|legal\w*|zoning|sealing|mcd rules?)\b", "licences and rules. Check with MCD and FSSAI"),
    "future": (r"\b(next (year|month)|in (20[3-9]\d|five years|\d+ years)|future|forecast|predict (sales|growth)|by 20\d\d)\b", "the future"),
}
OUTSIDE = ("gurgaon", "gurugram", "noida", "ghaziabad", "faridabad", "dwarka", "rohini", "pitampura", "karol bagh", "connaught place",
           "chandni chowk", "kamla nagar", "north campus", "laxmi nagar", "rajouri", "janakpuri", "paharganj", "mumbai", "bangalore",
           "bengaluru", "pune", "hyderabad", "chennai", "kolkata", "jaipur", "chandigarh")


def missing_topics(question):
    q = question.lower()
    return [name for name, (words, _) in NO_DATA.items() if re.search(words, q)]


def outside_place(question):
    q = question.lower()
    return next((p.title() for p in OUTSIDE if re.search(rf"\b{p}\b", q)), None)


def numbers_in(value):
    """All numbers in any text or nested data."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, (int, float)):
        return {float(value)}
    if isinstance(value, dict):
        return set().union(set(), *(numbers_in(v) for v in value.values()))
    if isinstance(value, (list, tuple)):
        return set().union(set(), *(numbers_in(v) for v in value))
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", str(value)) if n.strip(",")}


def invented_numbers(text, sources):
    """Numbers in the text that are in no tool result and not in the question. Rounding is allowed, percent of a share too."""
    known = numbers_in(sources)
    def ok(n):
        return any(abs(n - k) < 1e-9 or round(k) == n or round(k, 1) == n or abs(n - round(k * 100)) < 1e-9 and k <= 1 for k in known)
    return sorted(n for n in numbers_in(text) if not ok(n))
