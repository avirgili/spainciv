"""Spain's two province codes: INE's (2 digits, the first two of every municipality code) and Eurostat's NUTS 3.

They match one to one except for the islands: NUTS 3 splits the Balearic province (07) and the two Canarian provinces
(35 Las Palmas, 38 Santa Cruz de Tenerife) into islands. The map's provinces are NUTS 3 (source `gisco_nuts`); INE
statistics (paro, renta) come by INE province.
"""

PROVINCE_NUTS3: dict[str, tuple[str, ...]] = {
    "01": ("ES211",), "02": ("ES421",), "03": ("ES521",), "04": ("ES611",), "05": ("ES411",), "06": ("ES431",),
    "07": ("ES531", "ES532", "ES533"), "08": ("ES511",), "09": ("ES412",), "10": ("ES432",), "11": ("ES612",),
    "12": ("ES522",), "13": ("ES422",), "14": ("ES613",), "15": ("ES111",), "16": ("ES423",), "17": ("ES512",),
    "18": ("ES614",), "19": ("ES424",), "20": ("ES212",), "21": ("ES615",), "22": ("ES241",), "23": ("ES616",),
    "24": ("ES413",), "25": ("ES513",), "26": ("ES230",), "27": ("ES112",), "28": ("ES300",), "29": ("ES617",),
    "30": ("ES620",), "31": ("ES220",), "32": ("ES113",), "33": ("ES120",), "34": ("ES414",),
    "35": ("ES704", "ES705", "ES708"), "36": ("ES114",), "37": ("ES415",), "38": ("ES703", "ES706", "ES707", "ES709"),
    "39": ("ES130",), "40": ("ES416",), "41": ("ES618",), "42": ("ES417",), "43": ("ES514",), "44": ("ES242",),
    "45": ("ES425",), "46": ("ES523",), "47": ("ES418",), "48": ("ES213",), "49": ("ES419",), "50": ("ES243",),
    "51": ("ES630",), "52": ("ES640",),
}
NUTS3_PROVINCE: dict[str, str] = {n: p for p, ns in PROVINCE_NUTS3.items() for n in ns}
