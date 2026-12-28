"""The keyword baseline the AI reader must beat (P12, Step D6).

Written from the rulebook (agent/reading_rules.md), the driver and company lists in
plab/config.py and the invented NEWS_EXAMPLES alone: no real headline, label or model
reading was seen. Word lists and regular expressions only. When unclear, severity 0.
"""

import re
import unicodedata

from plab import config


def words(*parts: str) -> re.Pattern:
    """Whole-word pattern matching any of the given expressions."""
    return re.compile(r"(?<![\w])(?:" + "|".join(parts) + r")(?![\w])")


# ---- word tables (all matched against lower-case text with hyphens turned into spaces)
US = words("us", "u s", "american?", "fed", "federal reserve", "fomc", "treasur(?:y|ies)",
           "wall street", r"s&p(?: ?500)?", "dow", "nasdaq")
FOREIGN = words(
    "uk", "britain", "british", "bank of (?:england|japan|canada|korea)", "boe", "boj", "ecb",
    "euro ?zone", "europe(?:an)?", "german[y]?", "france", "french", "italy", "italian", "spain",
    "japan(?:ese)?", "china", "chinese", "india[n]?", "rbi", "canad(?:a|ian)", "australia[n]?",
    "new zealand", "brazil(?:ian)?", "mexic(?:o|an)", "russia[n]?", "turk(?:ey|ish)", "korea[n]?",
    "pakistan(?:i)?", "nigeria[n]?", "kenya[n]?", "argentin\\w+", "south africa[n]?", "vietnam\\w*",
    "indonesia[n]?", "malaysia[n]?", "philippine\\w*", "thai(?:land)?", "swiss", "switzerland",
    "swed(?:en|ish)", "norw(?:ay|egian)", "hong kong", "taiwan\\w*", "singapore\\w*", "saudi",
    "egypt\\w*", "ghana\\w*", "bangladesh\\w*", "sri lanka\\w*", "dubai", "uae", "israel\\w*")

SUBJECTS = {
    "rates": words("fed", "federal reserve", "fomc", r"treasury yields?", r"(?:us |bond )?yields",
                   "interest rates?", "mortgage rates?"),
    "inflation": words("inflation", "cpi", "pce", "(?:consumer|producer) prices?"),
    "credit": words("(?:credit|corporate(?: bond)?|junk(?: bond)?|high yield) spreads?",
                    "corporate bonds", "(?:major|big|large) (?:bank|lender)"),
    "equities": words("wall street", r"s&p(?: ?500)?", "dow(?: jones)?", "nasdaq",
                      "us (?:stocks?|shares|equities|stock market)",
                      r"(?<![\w ])(?:stocks|stock market)"),
    "emerging": words("emerging(?: |-)markets?(?: stocks| shares| equities)?"),
    "commodities": words("(?<!palm )(?<!olive )(?<!cooking )(?:crude(?: oil)?|oil)"
                         "(?! (?:stocks?|shares|compan|firm|giant|producer|major))",
                         "brent", "wti", "opec", "commodit(?:y|ies)"),
    "gold": words("(?<!wins )(?<!win )(?<!won )gold(?! (?:medal|coast|loan|miner|stocks?))",
                  "bullion"),
    "dollar": words("(?<!billion )(?<!million )(?:us )?dollar(?: index)?"),
    "india": words("sensex", "nifty", "dalal street",
                   "indian? (?:stocks|shares|equities|stock markets?|markets|economy)"),
    "china": words("(?:china|chinese|china's) (?:stocks|shares|equities|stock markets?|markets|"
                   "economy)", "shanghai composite", "csi ?300", "china(?= unveils .*(?:economy|"
                   "stimulus))"),
    "property": words("(?:home|house|property) (?:sales|prices|values)", "commercial property",
                      "real estate", "reits?", "office vacanc(?:y|ies)", "housing market"),
    "technology": words("(?:tech|technology|chip|semiconductor) (?:stocks|shares|sector)",
                        "big tech"),
    "crypto": words("(?:bitcoin|btc)(?! (?:miner|mining|company|firm))",
                    "crypto(?:currency)? market", "cryptocurrencies"),
}
US_ONLY = ("rates", "inflation", "credit", "equities", "property", "technology")

UP = words("ris(?:es?|ing)", "rose", "climbs?", "jumps?", "surg(?:es?|ing)", "soars?",
           "rall(?:y|ies)", "gains?", "higher", "up", "spikes?", "rebounds?", "advances?", "firms",
           "strengthens?", "record high", "rockets?", "increases?", "accelerates?",
           "heats up")
DOWN = words("falls?", "fell", "falling", "drops?", "slides?", "slips?", "sinks?", "tumbles?",
             "plunges?", "crash(?:es)?", "slumps?", "lower", "down", "declines?", "eas(?:es?|ing)",
             "cools?", "dips?", "weakens?", "sheds?", "loses?", "sell ?off", "retreats?", "sell")
# Words whose direction depends on what they act on; checked before UP and DOWN.
SPECIAL = {
    "rates": (words("rais(?:es?|ing)", "hikes?"),
              words("cuts?", "cutting", "slash(?:es|ing)?", "lowers")),
    "credit": (words("widens?", "widening", "bankrupt\\w*", "fails?", "collapses?"),
               words("narrows?", "tightens?")),
    "commodities": (words("cuts? (?:\\w+ )?(?:output|production|supply)"),
                    words("(?:raises?|boosts?|lifts?) (?:\\w+ )?(?:output|production|supply)")),
    "china": (words("stimulus"), None),
    "company": (words("beats?", "tops (?:estimates|expectations|forecasts)", "upgraded",
                      "(?:raises?|lifts?) (?:its )?(?:\\w+ )?(?:outlook|forecast|guidance)"),
                words("misses", "miss", "downgraded",
                      "(?:cuts?|lowers?) (?:its )?(?:\\w+ )?(?:outlook|forecast|guidance)")),
}
FLAT = words("unchanged", "steady", "flat", "little changed", "holds?", "not", "no change")

SEVERE = words("crash(?:es|ed)?", "emergency", "(?:major|big|large) (?:bank|lender) (?:fails|"
               "collapses)", "war (?:closes|blocks|shuts|spreads)",
               "(?:major|big|large) (?:bank|lender) files for bankruptcy",
               "war (?:\\w+ )?(?:closes?|blocks?|shuts?)", "(?:worst|biggest) (?:one )?day",
               "record (?:plunge|drop|fall|surge|jump)", "black (?:monday|friday)")
NOTABLE = words("jumps?", "slumps?", "surg(?:es?|ing)", "soars?", "tumbles?", "plunges?", "spikes?",
                "rockets?", "unexpected(?:ly)?", "surprise[sd]?", "beats?", "misses", "sanctions?",
                "tariffs?", "(?:more|less|higher|lower) than (?:expected|forecast)",
                "bankrupt\\w*")
# A closed supply route lifts prices, wherever the words sit in the clause.
ROUTE = words("(?:closes?|blocks?|shuts) (?:\\w+ ){0,4}route", "route (?:closed|blocked|shut)")

# ---- exclusions
QUESTION = re.compile(r"\?|^(?:how|why|what|should|is|are|will|can|could|would|where|when|which)\b")
ADVICE = words("how to", "should (?:you|i|investors)", "(?:stocks?|shares) to (?:buy|sell|watch)",
               "to buy now", "buy or sell", "top picks?", "stock tips?", "opinion", "column",
               "editorial", "commentary", "explainer", "explained", "history of")
PREVIEW = words("forecasts?", "outlook", "preview", "predict\\w*", "prediction", "ahead of",
                "week ahead", "what to expect", "price target")
# These zero only the clause they are in: another clause may still report a move.
MODAL = words("will", "could", "may(?! \\d)", "might", "expected to", "set to", "likely to",
              "poised to", "hopes?", "bets?", "odds")
NOT_AHEAD = re.compile(r"(?:than (?:expected|forecasts?)|(?:beats?|misses|tops) [\w ]*?"
                       r"(?:forecasts?|expectations|estimates)|(?:after|on) [\w ]*?forecasts?|"
                       r"(?:raises?|lifts?|cuts?|lowers?) (?:its )?(?:\w+ )?"
                       r"(?:outlook|forecast))")
PERIOD = words("(?:this|last|past|for the|over the) (?:week|month|quarter|year|decade)",
               "(?:weekly|monthly|yearly|annual) (?:gain|loss|drop|rise|fall|decline|advance)",
               "(?:in|for|over) (?:a|the|\\w+) (?:(?:straight|consecutive) )?(?:weeks?|months?|"
               "years?|quarters?|decades?)", "(?:for (?:a|the) \\w+ (?:week|month|year))",
               "since", "year to date", "ytd", "in 20\\d\\d")
LISTS = words("(?:price|rate)s? today", "today's (?:price|rate)s?", "check (?:latest )?(?:price|"
              "rate)s?", "city wise", "market size", "cagr", "market report")
# A level reached today is today's move, whatever period describes the level.
LEVEL = re.compile(
    r"(?:(?:hits?|reach(?:es)?|touch(?:es)?|at|to) (?:an? )?(?:new |fresh )?(?:record |all time |"
    r"(?:\w+ )?(?:day|week|month|year|decade)s? )?(?P<a>high|low)(?:est)?"
    r"|(?:hits?|reach(?:es)?|touch(?:es)?|at|to) (?:its |the )?(?P<b>high|low)est)\b"
    r"(?: (?:level|point|close))?(?: (?:in|since) (?:\w+ )?\w+)?")
# "since" inside a superlative dates the record, not the move.
RECORD_SINCE = re.compile(r"((?:biggest|worst|best|largest|steepest|sharpest) [\w ]*?) since \w+"
                          r"(?: \d+)?")
# A dollar quoted against, or named after, a smaller currency.
SMALL_CURRENCY = words("rupee", "peso", "naira", "rand", "lira", "won(?= )", "ringgit", "baht",
                       "shilling", "taka", "cedi", "ruble", "rouble", "zloty", "dong",
                       "(?:australian|canadian|new zealand|hong kong|singapore|taiwan) dollar")

# ---- companies
NAMED = {t: words(name.lower(), t.lower(), *(["jp morgan"] if t == "JPM" else []))
         for t, name in config.LIVE_COMPANIES.items()}
SPEAKER = words("says?", "sees?", "warns?", "analysts?", "strategists?", "ceo")
# What a company's own news looks like, right after its name.
OWN = (r"(?:shares|stock|(?:(?:quarterly|net|annual) )?(?:profit|earnings|revenue)|beats|misses|"
       r"(?:raises|lifts|cuts|lowers) (?:its )?(?:\w+ )?(?:outlook|forecast|guidance))(?!\w)")
OTHER = re.compile(
    r"(?:^|[,;:] )(?:(?i:shares of) (?P<a>[A-Z]\w+)|"
    r"(?P<b>(?:[A-Z][\w&.']+ ){1,3}?)(?=(?i:" + OWN + ")))", re.ASCII)
MARKET_WORD = words("us", "asia\\w*", "global", "world", "european?", "bank", "oil", "gold",
                    "tech\\w*", "chip", "emerging", "market", "china", "chinese", "indian?",
                    "japan\\w*", "energy", "industrial", "corporate", "company",
                    "factory", "quarterly", "net", "annual", "sector",
                    "auto", "metal", "small cap", "these", "some", "the")

# Events the severity table names that need no direction word, where the market is clear.
EVENTS = (
    ("commodities", 1, re.compile(
        r"(?=.*\b(?:war|attacks?|military|missiles?)\b)(?=.*\b(?:clos\w+|shuts?|block\w*)\b)"
        r".*\b(?:strait|canal|shipping|supply route|pipeline)\b")),
    ("commodities", 1, re.compile(r"\bnew [\w ]*?sanctions? (?:on|against) (?:[\w']+ )?"
                                  r"(?:oil|crude)\b")),
    ("china", -1, re.compile(r"\bnew [\w ]*?tariffs? on (?:china|chinese)\b")),
)
# A sanction or tariff only talked about, or taken away, is not a new one.
UNDONE = words("weighs?", "considers?", "threatens?", "lifts?", "eases?", "scraps?", "removes?",
               "drops?", "pauses?", "delays?")
CLAUSE = re.compile(r"; |, |: | \| | (?:as|while|after|but|amid|on|following|"
                    r"despite) ")
PERCENT = re.compile(r"(\d+(?:\.\d+)?) ?(?:%|percent|per cent)")


def clean(title: str) -> str:
    """One spelling for quotes, hyphens, dots in U.S. and spaces; case is kept."""
    text = unicodedata.normalize("NFKC", title).replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"\bU\.S\.(?:A\.)?", "US", text)
    text = re.sub(r"(?<=\w)-(?=\w)", " ", text).replace(" - ", "; ")
    return " ".join(text.split())


def excluded(text: str) -> bool:
    """Questions, advice, opinion, forecasts, previews, price lists and longer periods."""
    today = RECORD_SINCE.sub(r"\1", LEVEL.sub(" ", text))
    if any(p.search(today) for p in (QUESTION, ADVICE, LISTS, PERIOD)):
        return True
    return bool(PREVIEW.search(NOT_AHEAD.sub(" ", text)))


def direction(driver: str, clause: str, subject: re.Match) -> int:
    """+1 or -1 from the first direction word after the subject, else just before it; 0 if none."""
    if driver == "commodities" and ROUTE.search(clause):
        return 1
    if level := LEVEL.search(clause, subject.end()):
        return 1 if "high" in (level["a"], level["b"]) else -1
    special = SPECIAL.get(driver.split(":")[0], (None, None))
    after, before = clause[subject.end():], " ".join(clause[:subject.start()].split()[-4:])
    for part, pick in ((after, 0), (before, -1)):
        hits = []
        for way, patterns in ((1, (special[0], UP)), (-1, (special[1], DOWN))):
            for rank, pattern in enumerate(patterns):
                found = list(pattern.finditer(part)) if pattern else []
                if found:
                    hits.append((rank, abs(found[pick].start()), way))
        if hits:
            # A special word outranks a plain one; then the word nearest the subject wins.
            rank, start, way = min(hits, key=lambda h: (h[0], h[1] if pick == 0 else -h[1]))
            return 0 if FLAT.search(part[:start]) else way
    return 0


def allowed(driver: str, text: str) -> bool:
    """US-only drivers need US words if another country is named; dollar needs major currencies."""
    if driver in US_ONLY and FOREIGN.search(text) and not US.search(text):
        return False
    return not (driver == "dollar" and SMALL_CURRENCY.search(text))


def subjects(clause: str, raw: str) -> list[tuple[str, re.Match]]:
    """Every driver a clause is about. `raw` keeps capitals, for other companies' names."""
    found = [(d, m) for d, p in SUBJECTS.items() if (m := p.search(clause))]
    for ticker, pattern in NAMED.items():
        # A company that only speaks is skipped; news of its own shares or results is not.
        own = re.search(pattern.pattern + r"(?:'s)? (?:says its )?" + OWN, clause)
        if (match := pattern.search(clause)) and (own or not SPEAKER.search(clause)):
            found.append((f"company:{ticker}", match))
    if not found and (name := OTHER.search(raw)):
        group = "a" if name["a"] else "b"
        lowered = name[group].lower()
        if not (MARKET_WORD.search(lowered) or FOREIGN.search(lowered)):
            found.append(("company:other", re.compile(re.escape(name[group].strip().lower()))
                          .search(clause)))
    # "Stocks and Bitcoin fall": the whole-market word is not at the start of the clause.
    if re.match(r"(?:stocks|shares) and ", clause) and all(d != "equities" for d, _ in found):
        found.append(("equities", re.match("stocks|shares", clause)))
    return [(d, m) for d, m in found if m]


def size(drivers: list, clauses: list[str], text: str) -> int:
    """Severity of a headline that has a direction, from the rulebook's table."""
    for name, _ in drivers:
        if name in ("equities", "technology", "property") or name.startswith("company:"):
            # A stated one-day size of a US share move overrides the words used for it.
            for clause in clauses:
                move = PERCENT.search(clause)
                if move and not re.search(r"profit|revenue|sales|earnings", clause):
                    percent = float(move[1])
                    return 1 if percent < 1 else 2 if percent <= 4 else 3
    if RECORD_SINCE.search(text):  # "biggest fall since March" is large, not 1 in 100
        return 2
    if SEVERE.search(text):
        return 3
    if re.search(r"in line with", text):
        return 1
    return 2 if NOTABLE.search(text) else 1


def read(title: str) -> dict:
    """The headline's severity (0-3) and at most two [driver, direction] pairs."""
    original = clean(title)
    text = original.lower()
    drivers: list[list] = []
    clauses: list[str] = []
    if not excluded(text):
        for raw in CLAUSE.split(original):
            clause = raw.lower()
            if MODAL.search(clause):
                continue
            clauses.append(clause)
            for name, match in sorted(subjects(clause, raw), key=lambda s: s[1].start()):
                if name in [d for d, _ in drivers] or not allowed(name, text):
                    continue
                if way := direction(name, clause, match):
                    drivers.append([name, way])
        if not (MODAL.search(text) or UNDONE.search(text)):
            for name, way, event in EVENTS:
                if event.search(text) and name not in [d for d, _ in drivers]:
                    drivers.append([name, way])
    drivers = drivers[: config.LIVE_MAX_DRIVERS]
    return {"severity": size(drivers, clauses, text) if drivers else 0, "drivers": drivers}
