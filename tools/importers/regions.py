"""ISO 3166-2 regions and which touch, for the countries whose importer knows a transmitter's region.

US, CA, MX with the pairs that touch (a common land border or a short water crossing); PL and AT by name only, their
borders come from areas.py."""

US = """AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC District of Columbia
FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland
MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey
NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island
SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin
WY Wyoming|PR Puerto Rico|VI U.S. Virgin Islands|GU Guam|AS American Samoa|MP Northern Mariana Islands"""
US_PAIRS = """AL-FL AL-GA AL-MS AL-TN AK-CA:BC AK-CA:YT AZ-CA AZ-CO AZ-NM AZ-NV AZ-UT AZ-MX:SON AZ-MX:BCN AR-LA AR-MO AR-MS AR-OK AR-TN AR-TX
CA-NV CA-OR CA-MX:BCN CO-KS CO-NE CO-NM CO-OK CO-UT CO-WY CT-MA CT-NY CT-RI DE-MD DE-NJ DE-PA DC-MD DC-VA FL-GA GA-NC GA-SC GA-TN
ID-MT ID-NV ID-OR ID-UT ID-WA ID-WY ID-CA:BC IL-IA IL-IN IL-KY IL-MI IL-MO IL-WI IN-KY IN-MI IN-OH IA-MN IA-MO IA-NE IA-SD IA-WI
KS-MO KS-NE KS-OK KY-MO KY-OH KY-TN KY-VA KY-WV LA-MS LA-TX ME-NH ME-CA:NB ME-CA:QC MD-PA MD-VA MD-WV MA-NH MA-NY MA-RI MA-VT
MI-OH MI-WI MI-MN MI-CA:ON MN-ND MN-SD MN-WI MN-CA:ON MN-CA:MB MS-TN MO-NE MO-OK MO-TN MT-ND MT-SD MT-WY MT-CA:AB MT-CA:BC MT-CA:SK
NE-SD NE-WY NV-OR NV-UT NH-VT NH-CA:QC NJ-NY NJ-PA NM-OK NM-TX NM-UT NM-MX:CHH NM-MX:SON NY-PA NY-VT NY-RI NY-CA:ON NY-CA:QC NC-SC NC-TN NC-VA
ND-SD ND-CA:MB ND-CA:SK OH-PA OH-WV OH-CA:ON OK-TX OR-WA PA-WV PA-CA:ON SD-WY TN-VA TX-MX:CHH TX-MX:COA TX-MX:NLE TX-MX:TAM UT-WY VT-CA:QC
VA-WV WA-CA:BC PR-VI GU-MP"""

CA = """AB Alberta|BC British Columbia|MB Manitoba|NB New Brunswick|NL Newfoundland and Labrador|NS Nova Scotia|NT Northwest Territories
NU Nunavut|ON Ontario|PE Prince Edward Island|QC Québec|SK Saskatchewan|YT Yukon"""
CA_PAIRS = """AB-BC AB-NT AB-SK BC-NT BC-YT MB-NU MB-ON MB-SK NB-NS NB-PE NB-QC NL-QC NL-NS NS-PE NT-NU NT-SK NT-YT ON-QC PE-QC NU-QC"""

MX = """AGU Aguascalientes|BCN Baja California|BCS Baja California Sur|CAM Campeche|CHP Chiapas|CHH Chihuahua|COA Coahuila|COL Colima
CMX Ciudad de México|DUR Durango|GUA Guanajuato|GRO Guerrero|HID Hidalgo|JAL Jalisco|MEX México|MIC Michoacán|MOR Morelos|NAY Nayarit
NLE Nuevo León|OAX Oaxaca|PUE Puebla|QUE Querétaro|ROO Quintana Roo|SLP San Luis Potosí|SIN Sinaloa|SON Sonora|TAB Tabasco
TAM Tamaulipas|TLA Tlaxcala|VER Veracruz|YUC Yucatán|ZAC Zacatecas"""
MX_PAIRS = """AGU-JAL AGU-ZAC BCN-BCS BCN-SON BCS-SIN CAM-ROO CAM-TAB CAM-YUC CHP-OAX CHP-TAB CHP-VER CHH-COA CHH-DUR CHH-SIN CHH-SON COA-DUR COA-NLE
COA-SLP COA-ZAC COL-JAL COL-MIC CMX-MEX CMX-MOR DUR-NAY DUR-SIN DUR-ZAC GUA-JAL GUA-MIC GUA-QUE GUA-SLP GUA-ZAC GRO-MEX GRO-MIC GRO-MOR GRO-OAX GRO-PUE
HID-MEX HID-PUE HID-QUE HID-SLP HID-TLA HID-VER JAL-MIC JAL-NAY JAL-SLP JAL-ZAC MEX-MIC MEX-MOR MEX-PUE MEX-QUE MEX-TLA MIC-QUE MOR-PUE NAY-SIN NAY-ZAC
NLE-SLP NLE-TAM NLE-ZAC OAX-PUE OAX-VER PUE-TLA PUE-VER QUE-SLP ROO-YUC SLP-TAM SLP-VER SLP-ZAC SIN-SON TAB-VER TAM-VER"""

PL = """02 Dolnośląskie|04 Kujawsko-pomorskie|06 Lubelskie|08 Lubuskie|10 Łódzkie|12 Małopolskie|14 Mazowieckie|16 Opolskie|18 Podkarpackie
20 Podlaskie|22 Pomorskie|24 Śląskie|26 Świętokrzyskie|28 Warmińsko-mazurskie|30 Wielkopolskie|32 Zachodniopomorskie"""
AT = """1 Burgenland|2 Kärnten|3 Niederösterreich|4 Oberösterreich|5 Salzburg|6 Steiermark|7 Tirol|8 Vorarlberg|9 Wien"""


def names(cc):
    out = {}
    for item in globals()[cc].replace("\n", "|").split("|"):
        code, name = item.strip().split(" ", 1)
        out[f"{cc}-{code}"] = (name, "")
    return out


def borders(cc):
    """Both ways; the pairs across a border are written once, in the US list."""
    out = {}
    for own in ("US", "CA", "MX"):
        for pair in globals()[own + "_PAIRS"].split():
            a, b = pair.split("-", 1)
            a = f"{own}-{a}"
            b = b.replace(":", "-") if ":" in b else f"{own}-{b}"
            for x, y in ((a, b), (b, a)):
                if x[:2] == cc:
                    out[x] = out.get(x, "") + " " + y
    return out
