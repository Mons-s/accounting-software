"""
Common HSN / SAC code lookup for Indian businesses.

HSN_CODES  : dict  code → description
HSN_LIST   : list  sorted codes for combobox
UOM_LIST   : list  standard Indian units of measure
"""

HSN_CODES: dict[str, str] = {
    # ── Paints & Surface Coatings ───────────────────────────────────────────
    "3209": "Paints & varnishes (aqueous dispersion)",
    "3210": "Paints & varnishes (non-aqueous)",
    "3211": "Prepared driers",
    "3212": "Pigments dispersed, metallic powders & flakes",
    "3213": "Artists' / signboard painters' colours",
    "3214": "Glaziers' putty, caulking compounds, fillers",

    # ── Adhesives, Sealants & Chemicals ────────────────────────────────────
    "3506": "Adhesives, glues based on rubber/plastics",
    "3507": "Enzymes (industrial)",
    "3906": "Acrylic polymers (sealants, adhesives)",
    "4016": "Rubber seals, gaskets, O-rings",

    # ── Electrical & Electronics ────────────────────────────────────────────
    "8501": "Electric motors and generators",
    "8504": "Transformers, static converters (rectifiers)",
    "8507": "Electric accumulators (batteries)",
    "8513": "Portable electric lamps",
    "8516": "Electric water heaters, fans, ovens",
    "8536": "Electrical switches, fuses, relays ≤1000V",
    "8537": "Boards, panels, control desks",
    "8544": "Insulated wire, cable, optical-fibre cables",
    "8545": "Carbon electrodes",
    "9405": "Lamps and lighting fittings (LEDs, bulbs)",

    # ── Hardware & Fasteners ────────────────────────────────────────────────
    "7317": "Nails, tacks, drawing pins, staples (iron/steel)",
    "7318": "Screws, bolts, nuts, coach bolts, washers",
    "7301": "Sheet piling, angles, shapes of iron/steel",
    "7308": "Structures and parts of iron/steel",
    "7310": "Tanks, casks, cans of iron/steel",
    "7323": "Table, kitchen, household articles of iron/steel",
    "7415": "Nails, tacks (copper)",
    "8301": "Padlocks, locks, hasps, keys (base metal)",
    "8302": "Base metal mountings, hinges, fittings for furniture",
    "8481": "Taps, cocks, valves for pipes",

    # ── Clothing & Garments ─────────────────────────────────────────────────
    "6101": "Men's overcoats, cloaks (knitted)",
    "6102": "Women's overcoats, cloaks (knitted)",
    "6109": "T-shirts, singlets, vests (knitted)",
    "6110": "Jerseys, pullovers, sweatshirts (knitted)",
    "6111": "Babies' garments & accessories (knitted)",
    "6115": "Pantyhose, tights, stockings, socks (knitted)",
    "6201": "Men's overcoats, jackets (woven)",
    "6202": "Women's overcoats, jackets (woven)",
    "6203": "Men's suits, jackets, trousers (woven)",
    "6204": "Women's suits, jackets, skirts, dresses (woven)",
    "6205": "Men's or boys' shirts (woven)",
    "6206": "Women's or girls' blouses, shirts (woven)",
    "6207": "Men's underpants, briefs, nightshirts, pyjamas",
    "6208": "Women's slips, petticoats, nightdresses, pyjamas",
    "6209": "Babies' garments and accessories (woven)",
    "6211": "Track suits, ski suits, swimwear",
    "6213": "Handkerchiefs",
    "6214": "Shawls, scarves, veils",
    "6215": "Ties, bow ties, cravats",
    "6301": "Blankets and travelling rugs",
    "6302": "Bed linen, table linen, toilet linen",
    "6303": "Curtains, drapes, interior blinds",
    "6304": "Bedspreads, cushion covers",
    "6305": "Sacks and bags for packing",

    # ── Textiles (Fabric by the metre) ──────────────────────────────────────
    "5208": "Woven fabrics of cotton ≥85% ≤200g/m²",
    "5209": "Woven fabrics of cotton ≥85% >200g/m²",
    "5210": "Woven fabrics of cotton <85% ≤200g/m²",
    "5212": "Other woven fabrics of cotton",
    "5407": "Woven fabrics of synthetic filament yarn",
    "5408": "Woven fabrics of artificial filament yarn",
    "5512": "Woven fabrics of synthetic staple fibres ≥85%",
    "5515": "Other woven fabrics of synthetic staple fibres",

    # ── Logistics & Packaging ────────────────────────────────────────────────
    "3923": "Articles for conveyance / packing (plastic)",
    "3926": "Other articles of plastics",
    "4819": "Cartons, boxes, cases of paper/paperboard",
    "4821": "Labels of paper or paperboard",
    "6309": "Worn clothing and other worn articles",
    "8428": "Lifting, handling, loading, unloading machinery",
    "8609": "Containers for transport",
    "8716": "Trailers, semi-trailers, non-self-propelled",

    # ── General / Miscellaneous ──────────────────────────────────────────────
    "2309": "Animal feed preparations",
    "3406": "Candles, tapers, nightlights",
    "4820": "Registers, account books, notebooks, diaries",
    "4901": "Printed books, brochures, leaflets",
    "7013": "Glassware for table, kitchen, office",
    "8471": "Computers, printers and other peripherals",
    "8528": "Monitors, projectors, television receivers",
    "9018": "Medical instruments and appliances",
    "9403": "Other furniture",

    # ── SAC Codes (Services) ─────────────────────────────────────────────────
    "9954": "Construction services",
    "9971": "Financial and related services",
    "9972": "Real estate services",
    "9973": "Leasing or rental services",
    "9983": "Other professional, technical and business services",
    "9984": "Telecommunications and broadcasting services",
    "9985": "Support services",
    "9992": "Education services",
    "9993": "Human health and social work services",
    "9997": "Other services",
    "9999": "Services — not elsewhere classified",
}

# Sorted list of codes for combobox population
HSN_LIST: list[str] = sorted(HSN_CODES.keys())

# Standard Indian units of measure (GST-compliant UQC codes + common names)
UOM_LIST: list[str] = [
    "pcs",     # pieces
    "nos",     # numbers
    "NOS",     # numbers (formal/GST)
    "kg",      # kilograms
    "KGS",     # kilograms (formal/GST)
    "g",       # grams
    "mg",      # milligrams
    "L",       # litres
    "LTR",     # litres (formal/GST)
    "mL",      # millilitres
    "m",       # metres
    "MTR",     # metres (formal/GST)
    "cm",      # centimetres
    "mm",      # millimetres
    "sqm",     # square metres
    "SQM",     # square metres (formal)
    "sqft",    # square feet
    "sqyd",    # square yards
    "cum",     # cubic metres
    "pair",    # pair
    "PAR",     # pairs (formal/GST)
    "set",     # set
    "SET",     # set (formal/GST)
    "dozen",   # dozen
    "DOZ",     # dozen (formal/GST)
    "box",     # box
    "BOX",     # box (formal)
    "pack",    # pack
    "PAC",     # pack (formal/GST)
    "bag",     # bag
    "BAG",     # bag (formal)
    "roll",    # roll
    "ROL",     # roll (formal/GST)
    "sheet",   # sheet
    "SHT",     # sheet (formal)
    "tin",     # tin
    "bottle",  # bottle
    "BTL",     # bottle (formal/GST)
    "drum",    # drum
    "DRM",     # drum (formal)
    "carton",  # carton
    "CTN",     # carton (formal/GST)
    "bundle",  # bundle
    "BDL",     # bundle (formal/GST)
    "bale",    # bale
    "BAL",     # bale (formal/GST)
    "unit",    # generic unit
]
