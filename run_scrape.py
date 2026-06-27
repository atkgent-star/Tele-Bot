import asyncio
from datetime import date
from src.services.sequence_scraper import SequenceScraper

def fetch():
    loop = asyncio.get_event_loop()
    res = loop.run_until_complete(SequenceScraper.fetch_results(date(2026, 6, 6), "MB"))
    if res and res.get("success"):
        prizes = res["results"]
        print(prizes)
    else:
        print("NO_RESULTS")

if __name__ == "__main__":
    fetch()
