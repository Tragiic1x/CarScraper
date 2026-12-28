"""Styling that Streamlit's own theme settings can't do."""

# Colours have jobs: blue = clickable, green/yellow/red = deal quality, rest is neutral.
# Classes starting with "st-key-" come from the key= given to a container in app.py.
CSS = """
<style>
.stApp { background: #f4f7fc; }
.stAppHeader { background: transparent; }
.block-container { max-width: 1280px; padding-top: 2.5rem; }

.hero { text-align: center; padding: 3rem 1.5rem 5.5rem; border-radius: 2rem;
        background: linear-gradient(125deg, #14306e 0%, #2860d0 55%, #3f8fe8 100%); }
.hero h1 { color: #fff; font-size: clamp(2rem, 4.5vw, 3.4rem); font-weight: 800;
           letter-spacing: -0.03em; line-height: 1.1; margin: 0; padding: 0; }
.hero p { color: #dbe7ff; font-size: 1.1rem; margin: 0.6rem 0 0; }
.lineup { display: flex; justify-content: center; gap: 3%; margin-top: 2.5rem; }
.lineup img { width: 30%; }

.st-key-search_bar { position: relative; margin-top: -4.5rem; background: #fff; border-radius: 1.6rem; padding: 1.3rem 1.5rem;
                     box-shadow: 0 10px 35px rgba(0, 0, 0, 0.12); }
.st-key-filters { background: #e4ecfa; border-radius: 1.3rem; padding: 1rem; }
.st-key-filters [data-testid="stExpander"] details { background: #fff; border: 0; }

.cards { display: grid; gap: 1.2rem;
         grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); }
.card { background: #fff; border: 1px solid #d9dde6; border-radius: 1.4rem;
        padding: 0.8rem; box-shadow: 0 3px 10px rgba(0, 0, 0, 0.07);
        display: flex; flex-direction: column; color: #1f2329; }
.card { transition: transform 0.15s, box-shadow 0.15s; }
.card:hover { transform: translateY(-3px); box-shadow: 0 10px 26px rgba(20, 48, 110, 0.2); }
.photo { position: relative; border-radius: 1rem; overflow: hidden; aspect-ratio: 4 / 3;
         display: flex; align-items: center; padding: 0 1.2rem;
         background: linear-gradient(160deg, #e9f0fd, #cfdff9); }
.photo img { width: 100%; display: block; }
.photo .real { position: absolute; inset: 0; background-size: cover;
               background-position: center; }
.nophoto { position: absolute; bottom: 0.5rem; right: 0.8rem; font-size: 0.75rem;
           color: #4a659c; }
.tags { position: absolute; top: 0.6rem; left: 0.6rem; display: flex; gap: 0.35rem;
        flex-wrap: wrap; }
.tag { font-size: 0.75rem; font-weight: 700; padding: 0.15rem 0.6rem;
       border-radius: 1rem; color: #fff; background: #1f2329; }
.tag.drop { background: #1c7a43; }
.card h3 { font-size: 1.2rem; font-weight: 800; letter-spacing: -0.01em;
           margin: 0.8rem 0 0.1rem; padding: 0; }
.card .meta { color: #5c636e; font-size: 0.92rem; }
.card .row { display: flex; justify-content: space-between; align-items: center;
             gap: 0.5rem; margin: auto 0 0.6rem; padding-top: 0.9rem; }
.card .price { font-size: 1.4rem; font-weight: 800; }
.deal { font-weight: 700; font-size: 0.95rem; }
.deal::before { content: ""; display: inline-block; width: 0.75rem; height: 0.75rem;
                border-radius: 50%; margin-right: 0.4rem; background: var(--dot); }
.great { --dot: #1c7a43; } .good { --dot: #55b83b; } .fair { --dot: #e0a100; }
.weak { --dot: #d1462f; } .unknown { --dot: #9aa1ab; }
.card details { font-size: 0.88rem; color: #444b55; }
.card summary { cursor: pointer; color: #2860d0; font-weight: 600; }
.card ul { margin: 0.4rem 0 0; padding-left: 1.1rem; }
.card a.open { display: block; text-align: center; background: #2860d0; color: #fff;
               font-weight: 700; text-decoration: none; border-radius: 2rem;
               padding: 0.5rem; margin-top: 0.8rem; }
</style>
"""
