"""Common makes and models, for the search menus and for reading ads.

Add more freely. A make with an empty list still works, without a model menu.
"""

MODELS_BY_MAKE: dict[str, list[str]] = {
    "Acura": ["CSX", "EL", "MDX", "RDX", "TL", "TSX"],
    "Audi": [],
    "BMW": ["X3", "X5"],
    "Buick": [],
    "Cadillac": [],
    "Chevrolet": [
        "Aveo", "Cobalt", "Cruze", "Equinox", "Impala", "Malibu", "Silverado", "Traverse",
    ],
    "Chrysler": ["300", "Sebring", "Town & Country"],
    "Dodge": [
        "Caravan", "Charger", "Grand Caravan", "Journey", "Ram 1500", "Ram 2500",
    ],
    "Ford": ["Edge", "Escape", "F-150", "F-250", "Fiesta", "Focus", "Fusion"],
    "GMC": ["Acadia", "Sierra", "Terrain"],
    "Honda": ["Accord", "Civic", "CR-V", "Fit", "Odyssey", "Pilot"],
    "Hyundai": ["Accent", "Elantra", "Santa Fe", "Sonata", "Tucson"],
    "Infiniti": ["G35", "QX56"],
    "Jeep": ["Compass", "Grand Cherokee", "Liberty", "Patriot", "Wrangler"],
    "Kia": ["Forte", "Rio", "Sorento", "Soul", "Sportage"],
    "Lexus": ["ES 350", "GX 470", "IS 250", "RX 350"],
    "Lincoln": ["MKX", "MKZ"],
    "Mazda": ["3", "5", "6", "CX-7", "Tribute"],
    "Mercedes-Benz": [],
    "MINI": ["Cooper"],
    "Mitsubishi": [],
    "Nissan": ["Altima", "Rogue", "Sentra", "Versa"],
    "Pontiac": ["G5", "G6", "Montana", "Vibe"],
    "Ram": ["1500", "2500"],
    "Saturn": ["Ion", "Vue"],
    "Subaru": ["Forester", "Impreza", "Legacy", "Outback"],
    "Suzuki": [],
    "Toyota": [
        "Camry", "Corolla", "Echo", "Highlander", "Matrix", "RAV4", "Sienna", "Yaris",
    ],
    "Volkswagen": ["Golf", "Jetta", "Passat", "Tiguan"],
    "Volvo": [],
}

MAKE_NICKNAMES = {"chevy": "Chevrolet", "mercedes": "Mercedes-Benz", "vw": "Volkswagen"}
