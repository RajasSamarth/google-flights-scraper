"""Curated airport index for instant autocomplete (offline, no network on keystroke)."""
from __future__ import annotations

# code, city, name, country
AIRPORTS: list[dict] = [
    {"code": "BOM", "city": "Mumbai", "name": "Chhatrapati Shivaji Maharaj Intl", "country": "India"},
    {"code": "DEL", "city": "New Delhi", "name": "Indira Gandhi Intl", "country": "India"},
    {"code": "BLR", "city": "Bengaluru", "name": "Kempegowda Intl", "country": "India"},
    {"code": "MAA", "city": "Chennai", "name": "Chennai Intl", "country": "India"},
    {"code": "CCU", "city": "Kolkata", "name": "Netaji Subhas Chandra Bose Intl", "country": "India"},
    {"code": "HYD", "city": "Hyderabad", "name": "Rajiv Gandhi Intl", "country": "India"},
    {"code": "AMD", "city": "Ahmedabad", "name": "Sardar Vallabhbhai Patel Intl", "country": "India"},
    {"code": "PNQ", "city": "Pune", "name": "Pune Intl", "country": "India"},
    {"code": "NAG", "city": "Nagpur", "name": "Dr Babasaheb Ambedkar Intl", "country": "India"},
    {"code": "JAI", "city": "Jaipur", "name": "Jaipur Intl", "country": "India"},
    {"code": "LKO", "city": "Lucknow", "name": "Chaudhary Charan Singh Intl", "country": "India"},
    {"code": "PAT", "city": "Patna", "name": "Jay Prakash Narayan Intl", "country": "India"},
    {"code": "BBI", "city": "Bhubaneswar", "name": "Biju Patnaik Intl", "country": "India"},
    {"code": "GAU", "city": "Guwahati", "name": "Lokpriya Gopinath Bordoloi Intl", "country": "India"},
    {"code": "COK", "city": "Kochi", "name": "Cochin Intl", "country": "India"},
    {"code": "TRV", "city": "Thiruvananthapuram", "name": "Trivandrum Intl", "country": "India"},
    {"code": "CCJ", "city": "Kozhikode", "name": "Calicut Intl", "country": "India"},
    {"code": "GOI", "city": "Goa", "name": "Dabolim Intl", "country": "India"},
    {"code": "GOX", "city": "Goa", "name": "Manohar Intl Mopa", "country": "India"},
    {"code": "IDR", "city": "Indore", "name": "Devi Ahilyabai Holkar Intl", "country": "India"},
    {"code": "BHO", "city": "Bhopal", "name": "Raja Bhoj Intl", "country": "India"},
    {"code": "VNS", "city": "Varanasi", "name": "Lal Bahadur Shastri Intl", "country": "India"},
    {"code": "ATQ", "city": "Amritsar", "name": "Sri Guru Ram Dass Jee Intl", "country": "India"},
    {"code": "IXC", "city": "Chandigarh", "name": "Chandigarh Intl", "country": "India"},
    {"code": "SXR", "city": "Srinagar", "name": "Srinagar Intl", "country": "India"},
    {"code": "IXB", "city": "Bagdogra", "name": "Bagdogra Intl", "country": "India"},
    {"code": "RPR", "city": "Raipur", "name": "Swami Vivekananda Intl", "country": "India"},
    {"code": "RGN", "city": "Ranchi", "name": "Birsa Munda Intl", "country": "India"},
    {"code": "VTZ", "city": "Visakhapatnam", "name": "Visakhapatnam Intl", "country": "India"},
    {"code": "TIR", "city": "Tirupati", "name": "Tirupati Intl", "country": "India"},
    {"code": "IXM", "city": "Madurai", "name": "Madurai Intl", "country": "India"},
    {"code": "CJB", "city": "Coimbatore", "name": "Coimbatore Intl", "country": "India"},
    {"code": "UDR", "city": "Udaipur", "name": "Maharana Pratap Intl", "country": "India"},
    {"code": "JDH", "city": "Jodhpur", "name": "Jodhpur Intl", "country": "India"},
    {"code": "DXB", "city": "Dubai", "name": "Dubai Intl", "country": "UAE"},
    {"code": "AUH", "city": "Abu Dhabi", "name": "Zayed Intl", "country": "UAE"},
    {"code": "SHJ", "city": "Sharjah", "name": "Sharjah Intl", "country": "UAE"},
    {"code": "DOH", "city": "Doha", "name": "Hamad Intl", "country": "Qatar"},
    {"code": "JED", "city": "Jeddah", "name": "King Abdulaziz Intl", "country": "Saudi Arabia"},
    {"code": "RUH", "city": "Riyadh", "name": "King Khalid Intl", "country": "Saudi Arabia"},
    {"code": "DMM", "city": "Dammam", "name": "King Fahd Intl", "country": "Saudi Arabia"},
    {"code": "MCT", "city": "Muscat", "name": "Muscat Intl", "country": "Oman"},
    {"code": "BAH", "city": "Bahrain", "name": "Bahrain Intl", "country": "Bahrain"},
    {"code": "KWI", "city": "Kuwait City", "name": "Kuwait Intl", "country": "Kuwait"},
    {"code": "SIN", "city": "Singapore", "name": "Changi Intl", "country": "Singapore"},
    {"code": "KUL", "city": "Kuala Lumpur", "name": "Kuala Lumpur Intl", "country": "Malaysia"},
    {"code": "BKK", "city": "Bangkok", "name": "Suvarnabhumi Intl", "country": "Thailand"},
    {"code": "HKG", "city": "Hong Kong", "name": "Hong Kong Intl", "country": "Hong Kong"},
    {"code": "ICN", "city": "Seoul", "name": "Incheon Intl", "country": "South Korea"},
    {"code": "NRT", "city": "Tokyo", "name": "Narita Intl", "country": "Japan"},
    {"code": "HND", "city": "Tokyo", "name": "Haneda Intl", "country": "Japan"},
    {"code": "PEK", "city": "Beijing", "name": "Capital Intl", "country": "China"},
    {"code": "PVG", "city": "Shanghai", "name": "Pudong Intl", "country": "China"},
    {"code": "SYD", "city": "Sydney", "name": "Kingsford Smith Intl", "country": "Australia"},
    {"code": "MEL", "city": "Melbourne", "name": "Melbourne Intl", "country": "Australia"},
    {"code": "LHR", "city": "London", "name": "Heathrow Intl", "country": "UK"},
    {"code": "LGW", "city": "London", "name": "Gatwick Intl", "country": "UK"},
    {"code": "CDG", "city": "Paris", "name": "Charles de Gaulle Intl", "country": "France"},
    {"code": "FRA", "city": "Frankfurt", "name": "Frankfurt Intl", "country": "Germany"},
    {"code": "AMS", "city": "Amsterdam", "name": "Schiphol Intl", "country": "Netherlands"},
    {"code": "IST", "city": "Istanbul", "name": "Istanbul Intl", "country": "Turkey"},
    {"code": "SAW", "city": "Istanbul", "name": "Sabiha Gokcen Intl", "country": "Turkey"},
    {"code": "FCO", "city": "Rome", "name": "Fiumicino Intl", "country": "Italy"},
    {"code": "MAD", "city": "Madrid", "name": "Barajas Intl", "country": "Spain"},
    {"code": "ZRH", "city": "Zurich", "name": "Zurich Intl", "country": "Switzerland"},
    {"code": "JFK", "city": "New York", "name": "John F Kennedy Intl", "country": "USA"},
    {"code": "EWR", "city": "New York", "name": "Newark Liberty Intl", "country": "USA"},
    {"code": "ORD", "city": "Chicago", "name": "O'Hare Intl", "country": "USA"},
    {"code": "SFO", "city": "San Francisco", "name": "San Francisco Intl", "country": "USA"},
    {"code": "LAX", "city": "Los Angeles", "name": "Los Angeles Intl", "country": "USA"},
    {"code": "YYZ", "city": "Toronto", "name": "Toronto Pearson Intl", "country": "Canada"},
    {"code": "YVR", "city": "Vancouver", "name": "Vancouver Intl", "country": "Canada"},
    {"code": "GRU", "city": "Sao Paulo", "name": "Guarulhos Intl", "country": "Brazil"},
    {"code": "JNB", "city": "Johannesburg", "name": "O R Tambo Intl", "country": "South Africa"},
    {"code": "NBO", "city": "Nairobi", "name": "Jomo Kenyatta Intl", "country": "Kenya"},
    {"code": "ADD", "city": "Addis Ababa", "name": "Bole Intl", "country": "Ethiopia"},
    {"code": "CMB", "city": "Colombo", "name": "Bandaranaike Intl", "country": "Sri Lanka"},
    {"code": "KTM", "city": "Kathmandu", "name": "Tribhuvan Intl", "country": "Nepal"},
    {"code": "DAC", "city": "Dhaka", "name": "Hazrat Shahjalal Intl", "country": "Bangladesh"},
    {"code": "MLE", "city": "Male", "name": "Velana Intl", "country": "Maldives"},
]
def suggest(query: str, limit: int = 8) -> list[dict]:
    q = (query or "").strip().lower()
    if len(q) < 1:
        return []
    ranked: list[tuple[int, dict]] = []
    for a in AIRPORTS:
        code, city, name = a["code"].lower(), a["city"].lower(), a["name"].lower()
        if code.startswith(q):
            ranked.append((0, a))
        elif city.startswith(q):
            ranked.append((1, a))
        elif q in code or q in city or q in name:
            ranked.append((2, a))
    ranked.sort(key=lambda t: (t[0], t[1]["city"], t[1]["code"]))
    seen, out = set(), []
    for _, a in ranked:
        if a["code"] in seen:
            continue
        seen.add(a["code"])
        out.append(a)
        if len(out) >= limit:
            break
    return out
