"""Resolve dated official sources and preserve the retrieved bytes in a private case."""
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
from importlib.resources import files
import json
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .storage import atomic_file, case_root, read_json, write_json, year_dir

JURISDICTIONS = "AB BC MB NB NL NS NT NU ON PE QC SK YT".split()
YEARS = range(2022, 2027)
CATALOG_DATE = "2026-12-05"
HOSTS = {
    "www.canada.ca",
    "www.revenuquebec.ca",
    "www.bankofcanada.ca",
    "www.banqueducanada.ca",
}
TOPICS = ("package", "rates", "filing", "benefits", "exchange", "northern")


def data(name):
    return json.loads(
        files("canadian_tax").joinpath("data", name).read_text(encoding="utf-8-sig")
    )


def select(year, jurisdiction, language="en", topic=None):
    if (
        year not in YEARS
        or jurisdiction not in JURISDICTIONS
        or language not in ("en", "fr")
    ):
        raise ValueError(
            "Select a 2022–2026 tax year, a Canadian jurisdiction and en or fr."
        )
    references = data("references.json")
    items = []

    def add(id_, group, publisher, url, status, form=None):
        if topic is None or topic == group:
            items.append(
                {
                    "id": id_,
                    "year": year,
                    "jurisdiction": jurisdiction,
                    "language": language,
                    "topic": group,
                    "publisher": publisher,
                    "url": url,
                    "status": status,
                    "form": form,
                    "catalogue_checked": CATALOG_DATE,
                }
            )

    if year == 2026:
        add(
            "T1-package",
            "package",
            "CRA",
            references["archive"][language],
            "awaiting-final-package",
            "T1",
        )
    else:
        url = data("package-index.json")[str(year)][jurisdiction][language]
        add("T1-package", "package", "CRA", url, "published", "T1")
    rate_page = {2025: "last-year.html", 2026: "current-year.html"}.get(
        year, "all-years.html"
    )
    add(
        "tax-brackets",
        "rates",
        "CRA",
        data("rate-sources.json")[rate_page][language],
        "published",
    )
    if jurisdiction == "QC":
        rq_root = "https://www.revenuquebec.ca"
        tp = {
            "en": "/en/online-services/forms-and-publications/current-details/tp-1-v/",
            "fr": "/fr/services-en-ligne/formulaires-et-publications/details-courant/tp-1/",
        }
        if year < 2025:
            rq_url = {
                "en": "/en/online-services/online-services/online-services/ordering-forms-and-publications/list-of-forms-and-publications-available-for-order/",
                "fr": "/fr/services-en-ligne/services-en-ligne/services-en-ligne/commande-de-formulaires-et-de-publications/liste-des-publications-et-de-formulaires-qui-peuvent-etre-commandes/",
            }[language]
            add(
                "TP1-package",
                "package",
                "Revenu Québec",
                rq_root + rq_url,
                "historical-order-index",
                f"TP-1.FG.{str(year)[-2:]}" + ("-V" if language == "en" else ""),
            )
        else:
            rates = {
                "en": "/en/citizens/your-situation/new-residents/the-quebec-tax-system/income-tax-rates/",
                "fr": "/fr/citoyens/declaration-de-revenus/produire-votre-declaration-de-revenus/taux-dimposition/",
            }
            add(
                "TP1-rates",
                "rates",
                "Revenu Québec",
                rq_root + rates[language],
                "published",
            )
            add(
                "TP1-package",
                "package",
                "Revenu Québec",
                rq_root + tp[language],
                "published" if year == 2025 else "awaiting-final-package",
                "TP-1",
            )
    for key in ("benefits", "exchange", "filing", "northern"):
        publisher = "Bank of Canada" if key == "exchange" else "CRA"
        add(
            key,
            key,
            publisher,
            references[key][language],
            "live-directory",
            "T2222" if key == "northern" else None,
        )
    return items


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if urlparse(url).hostname not in HOSTS or urlparse(url).scheme != "https":
            raise ValueError(
                "Official source redirected outside the approved publisher domains."
            )
        return super().redirect_request(req, fp, code, msg, headers, url)


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.heading = []
        self.in_heading = False

    def handle_starttag(self, tag, attrs):
        if tag in ("title", "h1"):
            self.in_heading = True

    def handle_endtag(self, tag):
        if tag in ("title", "h1"):
            self.in_heading = False

    def handle_data(self, data):
        self.parts.append(data)
        if self.in_heading:
            self.heading.append(data)


def check(folder, sources):
    """Check public pages, and keep immutable snapshots indexed by content hash."""
    cache = folder / "source-cache"
    previous = read_json(folder / "source-checks.json", {})
    result = dict(previous)
    opener = build_opener(OfficialRedirect())
    for row in sources:
        url = row["url"]
        if urlparse(url).scheme != "https" or urlparse(url).hostname not in HOSTS:
            raise ValueError("Expected a public official publisher URL.")
        record = dict(row, checked_on=date.today().isoformat())
        old = previous.get(url, {})
        try:
            request = Request(
                url,
                headers={
                    "User-Agent": "CanadianTaxSkills/1.0",
                    "Accept": "text/html",
                    "Accept-Language": f"{row['language']}-CA,{row['language']};q=0.9",
                },
            )
            with opener.open(request, timeout=15) as response:
                body = response.read(8_000_001)
                if len(body) > 8_000_000:
                    raise ValueError("Source exceeds the 8 MB page limit.")
            page = PageText()
            page.feed(body.decode("utf-8", errors="replace"))
            visible = " ".join(page.parts).casefold()
            if row["id"] == "T1-package" and row["status"] == "published":
                visible = " ".join(page.heading)
            record["sha256"] = digest = sha256(body).hexdigest()
            record["previous_sha256"] = old.get("sha256", old.get("previous_sha256"))
            record["changed"] = record["previous_sha256"] not in (None, digest)
            record["year_seen"] = str(row["year"]) in visible
            if row["status"] == "published" and not record["year_seen"]:
                record["check_status"] = "year-needs-review"
            elif record["changed"]:
                record["check_status"] = "content-changed-review"
            else:
                record["check_status"] = "retrieved"
            with atomic_file(cache / (digest + ".html"), binary=True) as out:
                out.write(body)
        except (OSError, URLError, ValueError) as error:
            record.update(
                check_status="unavailable",
                error=str(error),
                previous_sha256=old.get("sha256", old.get("previous_sha256")),
            )
        result[url] = record
    write_json(folder / "source-checks.json", result)
    return [result[row["url"]] for row in sources]


def run(args):
    folder = year_dir(case_root(args.case), args.year)
    facts = read_json(folder / "facts.json", {})
    jurisdiction = (args.jurisdiction or facts.get("jurisdiction") or "").upper()
    rows = select(args.year, jurisdiction, args.language, args.topic)
    if args.action == "check":
        return check(folder, rows)
    existing = read_json(folder / "sources.json", [])
    by_key = {(r["jurisdiction"], r["language"], r["id"]): r for r in existing}
    for row in rows:
        by_key[(row["jurisdiction"], row["language"], row["id"])] = row
    write_json(folder / "sources.json", list(by_key.values()))
    return rows


def register(subparsers):
    commands = subparsers.add_parser("resources").add_subparsers(
        dest="action", required=True
    )
    for action in ("resolve", "check"):
        p = commands.add_parser(action)
        p.add_argument("--case", required=True)
        p.add_argument("--year", type=int, choices=YEARS, required=True)
        p.add_argument("--jurisdiction", type=str.upper, choices=JURISDICTIONS)
        p.add_argument("--language", choices=("en", "fr"), default="en")
        p.add_argument("--topic", choices=TOPICS)
        p.set_defaults(run=run)
