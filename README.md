# Car Deal Hunter

A local web app that turns used-car search results into a ranked shortlist, because the cheapest car often isn't the best deal.

Copy a results page from Facebook Marketplace or Kijiji, paste it into the app, and every car on it is read, saved and ready to compare.

## Features

- **Bulk import:** reads the year, make, model, price, town and mileage of every car on a pasted page. Facebook pages also keep each ad's link and photo.
- **Clean-up:** skips motorcycles, tires and "wanted" ads, and doesn't save the same car twice.
- **Deal scores:** rates each car from 0 to 100 and explains why.
- **AI ad reader (optional):** finds the mileage and problems in a seller's description, for the user to check before saving.
- **Price drops:** remembers earlier prices and marks cars that got cheaper.
- **Warning signs:** rejects ads that mention problems such as a rebuilt title or a slipping transmission, while understanding phrases like "never rebuilt".
- **Safety recalls:** looks up US recalls for a model and year with the free NHTSA service.
- **Filters:** make, model, year, price, mileage and distance.

## Tech

**Built with:** Python, Streamlit, SQLite, pandas, JavaScript, HTML/CSS and pytest.

- **Text parsing:** regular expressions turn messy copied text into structured listings, with a separate parser for each site.
- **Custom paste component:** a small JavaScript component reads the copied page's HTML to keep ad links and photos, which a normal text box loses.
- **Matching repeat ads:** each ad is matched by its link, then by price and mileage, so two similar cars aren't mistaken for one car with a price drop.
- **AI with guardrails:** a cloud language model (gpt-oss-20b on Groq) returns JSON that follows a fixed schema. It must quote the ad, code checks that each quote is really there, and the mileage is calculated from the quote. The model never sees or sets a score.
- **Database:** SQLite stores listings and price history. Repeat imports update existing rows instead of adding duplicates.
- **Scoring engine:** plain, predictable Python with no database or network access, which makes it easy to test.
- **API calls:** recall lookups use timeouts, retries with increasing waits, and clear error messages.
- **Safe display:** text from ads is escaped and links are checked, so an ad can't inject code into the page.
- **Tests:** 250+ automated tests cover parsing, storage, scoring and the page itself.

## How the score works

Most of the score is the price divided by the distance the car probably has left:

```
cost per 10,000 km = price / ((expected lifespan - mileage) / 10,000)
```

The expected lifespan is a rough estimate: 350,000 km for Toyota and Honda, and 250,000 km for other makes. When at least three similar cars are saved, 40% of the score comes from comparing the price with their median. "As-is" ads lose a few points.

The AI has no part in the score. Missing details are never guessed. A car without a known price or mileage isn't scored until you add it.

## How accurate is the AI?

Measured with `evals/ad_reader_eval.py` on short, made-up ads:

| Ads | Mileage right | Problems found | False alarms |
|---|---|---|---|
| 12 new ads | 12 of 12 | 9 of 9 | 0 |
| 20 ads used to improve the instructions | 20 of 20 | 12 of 13 | 0 |

This is a small test, and real ads are longer and messier. That's why the user checks every result before saving, and why a separate word check also looks for serious problems such as a rebuilt title.

## Run it

You need Python 3.10 or newer. On macOS or Linux:

```
git clone https://github.com/Tragiic1x/CarScraper.git
cd CarScraper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Then:

1. Click **Set your area** and enter your town and province.
2. Click **Search**, and open Facebook Marketplace or Kijiji from the app.
3. Select and copy the whole results page.
4. Paste it into **Add cars from a results page**.
5. If a car has no mileage, type it in to get a score.

### Optional: turn on the AI ad reader

1. Get a free key from [Groq](https://console.groq.com/keys).
2. Copy `.env.example` to `.env` and paste your key after `GROQ_API_KEY=`.

Everything else works without a key.

## Run the tests

```
pytest
```

The tests use made-up cars and never contact a real website. To measure the real AI's accuracy on 32 made-up ads, add a key and run `python -m evals.ad_reader_eval`.

## Project layout

| Folder | What it does |
|---|---|
| `app.py` | The web page |
| `area.py` | Saves the user's area on their own computer |
| `scrapers/` | Reads pasted pages and builds search links |
| `scoring/` | Works out the scores and finds warning signs |
| `db/` | Saves cars and their price history in SQLite |
| `agent/` | Searching, saving, reading ads and recall lookups |
| `ui/` | Car cards, paste box and styling |
| `tests/` | Automated tests |
| `evals/` | Accuracy test for the AI ad reader |

## Good to know

- Made for shopping in Canada: prices are in CAD and distances in km.
- The app doesn't collect listings by itself. It only reads pages the user copies, because these sites don't allow automated collection.
- Your cars are saved on your own computer. Only descriptions you send to the AI ad reader go to Groq, with phone numbers and emails removed.
- A good score means a car is worth a look, not that it's safe to buy. Get it inspected first.
- Recalls are for a model and year. Only a VIN check shows whether one particular car was fixed.
