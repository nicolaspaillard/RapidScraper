#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║                   Liens RapidGator par artiste                   ║
╠══════════════════════════════════════════════════════════════════╣
║  Stratégie :                                                     ║
║  1. Cherche les pages de l'artiste via la recherche du site      ║
║  2. Visite chaque page trouvée                                   ║
║  3. Extrait tous les liens rapidgator.net                        ║
╚══════════════════════════════════════════════════════════════════╝

Usage :
    python lossless_artist_rapidgator.py -s "lossless" -a "Moby"
    python lossless_artist_rapidgator.py -s "lossless" -a "Daft Punk" -o daft_punk.txt
"""

import argparse
import sys
from pathlib import Path
import subprocess
from urllib.parse import urlparse
from urllib.parse import parse_qs

# ── Dépendances ──────────────────────────────────────────────────
try:
    import requests
    from bs4 import BeautifulSoup
    from patchright.sync_api import sync_playwright
    import pyperclip
except ImportError:
    print(
        "[*] Installation des dépendances : requests, beautifulsoup4, patchright, pyperclip..."
    )
    subprocess.check_output(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "requests",
            "beautifulsoup4",
            "patchright",
            "pyperclip",
        ]
    )
    import requests
    from bs4 import BeautifulSoup
    from patchright.sync_api import sync_playwright
    import pyperclip


# ── Constantes ───────────────────────────────────────────────────
BASE_LOSSLESS = "https://lossless-music.org"
BASE_1GABBA = "https://1gabba.pw"
BASE_GABBER = "https://gabber.od.ua"

SEARCH_LOSSLESS = BASE_LOSSLESS + "/search/node/"
SEARCH_GABBER = BASE_GABBER + "/tt?t="
SEARCH_1GABBA = BASE_1GABBA + "/frontpage?title="

SELECTOR_SEARCH_LOSSLESS = ".search-result .title a[href]"
SELECTOR_SEARCH_1GABBA = "a.ttl4reg[href]"
SELECTOR_SEARCH_GABBER = ".media-heading a[href]"

SELECTOR_NEXT_LOSSLESS = ".pagination .next a[href]"
SELECTOR_NEXT_1GABBA = ".pager .pager-next a[href]"
SELECTOR_NEXT_GABBER = ".pagination .next a[href]"

SELECTOR_LAST_LOSSLESS = ".pagination .pager-last a[href]"
SELECTOR_LAST_1GABBA = ".pager .pager-last a[href]"
SELECTOR_LAST_GABBER = ".pagination .pager-last a[href]"

SELECTOR_LINKS_LOSSLESS = ".fieldgnr a[href]"
SELECTOR_LINKS_1GABBA = ".dllinks a[href]"
SELECTOR_LINKS_GABBER = ".rlsmp3links a[href]"


# ── Helpers ──────────────────────────────────────────────────────
def get(
    session: requests.Session,
    url: str,
    user_agent: str = None,
    cookie: str = None,
    verbose: bool = False,
) -> BeautifulSoup | None:
    try:
        response = session.get(
            url,
            timeout=20,
            allow_redirects=True,
            headers={"User-Agent": user_agent} if user_agent else None,
            cookies={"cf_clearance": cookie} if cookie else None,
        )
        response.raise_for_status()
        log(f"  ✓ {url}  [{response.status_code}]", verbose)
        return BeautifulSoup(response.text, "html.parser")
    except requests.RequestException as exc:
        log(f"  ✗ {url}  → {exc}", verbose)
        return None


def log(msg: str, verbose: bool) -> None:
    if verbose:
        print(msg)


class Params:
    base: str
    search: str
    result: str
    next: str
    last: str
    user_agent: str
    cookie: str
    links: str


# ── Récupération du cookie CloudFlare ────────────────────────────
def cloudflare(url: str) -> tuple[str | None]:
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=False)
        except:
            subprocess.check_output(["patchright ", "install", "chromium"])
            browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(url)
        stop = False
        while not stop:
            cookies = context.cookies()
            for c in cookies:
                if c["name"] == "cf_clearance":
                    cookie = c["value"]
                    stop = True
                    break
            if not stop:
                page.wait_for_timeout(200)
        user_agent: str = page.evaluate("navigator.userAgent")
        browser.close()
        return (user_agent, cookie)


# ── Recherche des pages ──────────────────────────────────────────
def pages_search(
    session: requests.Session,
    artist: str,
    params: Params,
    verbose: bool = False,
) -> list[str]:
    pages: list[str] = []
    url: str | None = params.search + artist
    cnt: int = 0
    last: int | None = None
    while url:
        soup = get(session, url, params.user_agent, params.cookie)
        if not soup:
            break
        if not last:
            last = soup.select_one(params.last)
            last = int(parse_qs(urlparse(last["href"]).query)["page"][0]) if last else 0
        log(f"  [{cnt+1}/{last+1}] {url}", verbose)
        # Récupère les liens dans la page
        for search_result in soup.select(params.result):
            page = (
                search_result["href"]
                if search_result["href"].startswith("http")
                else params.base + search_result["href"]
            )
            if page not in pages:
                log(f"    {page}", verbose)
                pages.append(page)
        # Récupère le lien de la page suivante
        next = soup.select_one(params.next)
        url = params.base + next["href"] if next and next.get("href") else None
        if url:
            cnt += 1
    return pages


# ── Extraction des liens RapidGator ──────────────────────────────
def links_extract(
    session: requests.Session,
    pages_urls: list[str],
    params: Params,
    verbose: bool = False,
) -> list[str]:
    links: list[str] = []
    for i, page_url in enumerate(pages_urls, 1):
        log(f"  [{i}/{len(pages_urls)}] {page_url}", verbose)
        soup = get(session, page_url, params.user_agent, params.cookie)
        if soup:
            for link in soup.select(params.links):
                if "rapidgator.net/" in link["href"] and link["href"] not in links:
                    links.append(link["href"])
    return links


# ── Affichage ────────────────────────────────────────────────────
def links_print(links: list[str], artist: str) -> None:
    total = len(links)
    print(f"\n{'═'*64}")
    print(f"  Artiste : {artist}")
    print(f"  Liens RapidGator : {total}")
    print(f"{'═'*64}")
    for link in links:
        print(f"{link}")


# ── Sauvegarde ───────────────────────────────────────────────────
def links_save(links: list[str], artist: str, path: str) -> None:
    out = Path(path)
    with out.open("w", encoding="utf-8") as f:
        f.write(f"# Liens RapidGator — {artist}\n\n")
        for link in links:
            f.write(link + "\n")
    print(f"Sauvegardé dans : {out.resolve()}")


# ── Main ─────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Liste les liens RapidGator d'un artiste",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--artist",
        "-a",
        help='Nom de l\'artiste (ex: "Daft Punk")',
        default=None,
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Fichier de sortie .txt (optionnel)",
        default=None,
    )
    parser.add_argument(
        "--verbose",
        "-v",
        help="Affiche le détail des requêtes",
        action="store_true",
    )
    parser.add_argument(
        "--site",
        "-s",
        help='Choisit le site à utiliser (lossless-music.org: -s "lossless", 1gabba.pw: -s "1gabba", gabber.od.ua: -s "gabber")',
        default=None,
    )
    args = parser.parse_args()
    artist = args.artist.strip() if args.artist else input("Artiste : ")
    site = (
        args.site.strip()
        if args.site
        else input(
            "Site (lossless-music.org: lossless, 1gabba.pw: 1gabba, gabber.od.ua: gabber) : "
        )
    )

    params: Params = Params()
    match site:
        case "lossless":
            params.base = BASE_LOSSLESS
            params.search = SEARCH_LOSSLESS
            params.result = SELECTOR_SEARCH_LOSSLESS
            params.next = SELECTOR_NEXT_LOSSLESS
            params.last = SELECTOR_LAST_LOSSLESS
            params.links = SELECTOR_LINKS_LOSSLESS
        case "1gabba":
            params.base = BASE_1GABBA
            params.search = SEARCH_1GABBA
            params.result = SELECTOR_SEARCH_1GABBA
            params.next = SELECTOR_NEXT_1GABBA
            params.last = SELECTOR_LAST_1GABBA
            params.links = SELECTOR_LINKS_1GABBA
        case "gabber":
            params.base = BASE_GABBER
            params.search = SEARCH_GABBER
            params.result = SELECTOR_SEARCH_GABBER
            params.next = SELECTOR_NEXT_GABBER
            params.last = SELECTOR_LAST_GABBER
            params.links = SELECTOR_LINKS_GABBER

    params.user_agent, params.cookie = (
        cloudflare(params.base) if site in ["gabber", "lossless"] else (None, None)
    )
    session: requests.Session = requests.Session()

    print(f"\n1/2 Recherche de : « {artist} »")
    pages: list[str] = pages_search(session, artist, params, args.verbose)
    if not pages:
        sys.exit(0)

    print("\n2/2  Extraction des liens RapidGator…")
    links: list[str] = links_extract(session, pages, params, args.verbose)

    # ── Résultats ─────────────────────────────────────────────────
    links_print(links, artist)

    if args.output:
        links_save(links, artist, args.output)

    pyperclip.copy("\n".join(links))
    print(f"→ {len(links)} liens copiés dans le presse-papiers.")


if __name__ == "__main__":
    main()
