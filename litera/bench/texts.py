"""Sample texts for the benchmark sets (written for Litera; free to reuse)."""

ENGLISH = [
    "Meet me at the library at half past four.",
    "The train to Ankara leaves from platform 3.",
    "Please bring two copies of the final report.",
    "Our team presents the project on 15 December.",
    "Buy milk, eggs, bread and a few apples.",
    "The quick brown fox jumps over the lazy dog.",
    "Turn off the lights before you leave the lab.",
    "Exam room changed to B-204, starts at 9:30.",
    "Call Oliver back about the camera settings.",
    "Water the plants every Monday and Thursday.",
    "Image processing makes old photos readable.",
    "Remember to save your work every ten minutes.",
    "The museum is closed on public holidays.",
    "Coffee machine on the second floor is broken.",
    "Read chapters 5 and 6 before the next class.",
    "Happy birthday! Wishing you a wonderful year.",
    "Total: 42.50 USD, paid by card at 18:05.",
    "Keep the receipt for returns within 30 days.",
    "Shadows and glare are hard for a camera.",
    "Handwriting changes from person to person.",
    "Send the slides to everyone by Friday noon.",
    "The weather will be cold and windy tomorrow.",
    "Do not park in front of the garage door.",
    "Wi-Fi password is written on the fridge.",
]

# Article 1 of the Universal Declaration of Human Rights and short everyday
# sentences, one entry per writing system. (code, script, rtl, text)
SCRIPTS = [
    ("deu", "Latin", False, "Alle Menschen sind frei und gleich\nan Würde und Rechten geboren.\nGrüße aus der Straße am Fluss."),
    ("fra", "Latin", False, "Tous les êtres humains naissent libres\net égaux en dignité et en droits.\nÀ bientôt, ma très chère amie."),
    ("spa", "Latin", False, "Todos los seres humanos nacen libres\ne iguales en dignidad y derechos.\n¿Dónde está la estación? Mañana."),
    ("pol", "Latin", False, "Wszyscy ludzie rodzą się wolni\ni równi pod względem swej godności.\nŻółć, łódź i gęś są w zeszycie."),
    ("rus", "Cyrillic", False, "Все люди рождаются свободными\nи равными в своём достоинстве и правах.\nСегодня хорошая погода."),
    ("ukr", "Cyrillic", False, "Усі люди народжуються вільними\nі рівними у своїй гідності та правах.\nДякую за допомогу, друже."),
    ("ell", "Greek", False, "Όλοι οι άνθρωποι γεννιούνται ελεύθεροι\nκαι ίσοι στην αξιοπρέπεια και τα δικαιώματα.\nΚαλημέρα από την Αθήνα."),
    ("ara", "Arabic", True, "يولد جميع الناس أحرارا متساوين\nفي الكرامة والحقوق\nمرحبا بكم في المكتبة"),
    ("heb", "Hebrew", True, "כל בני האדם נולדו בני חורין\nושווים בערכם ובזכויותיהם\nשלום וברוכים הבאים"),
    ("hin", "Devanagari", False, "सभी मनुष्यों को गौरव और अधिकारों के\nमामले में जन्मजात स्वतन्त्रता प्राप्त है।\nआज मौसम बहुत अच्छा है।"),
    ("tha", "Thai", False, "มนุษย์ทั้งหลายเกิดมามีอิสระ\nและเสมอภาคกันในเกียรติศักดิ์และสิทธิ\nสวัสดีตอนเช้า"),
    ("kat", "Georgian", False, "ყველა ადამიანი იბადება თავისუფალი\nდა თანასწორი თავისი ღირსებითა და უფლებებით.\nგამარჯობა, მეგობარო."),
    ("hye", "Armenian", False, "Բոլոր մարդիկ ծնվում են ազատ\nու հավասար իրենց արժանապատվությամբ\nու իրավունքներով։"),
    ("chi_sim", "Han", False, "人人生而自由，在尊严和权利上一律平等。\n他们赋有理性和良心。\n今天天气很好。"),
    ("jpn", "Japanese", False, "すべての人間は、生まれながらにして自由であり、\nかつ、尊厳と権利とについて平等である。\n今日はいい天気ですね。"),
    ("kor", "Hangul", False, "모든 인간은 태어날 때부터 자유로우며\n그 존엄과 권리에 있어 동등하다.\n오늘 날씨가 정말 좋네요."),
]

# Fonts per writing system (file names inside the Google Fonts checkout or system fonts).
SCRIPT_FONTS = {
    "Latin": ["NotoSans[wdth,wght].ttf", "NotoSerif[wdth,wght].ttf"],
    "Cyrillic": ["NotoSans[wdth,wght].ttf", "NotoSerif[wdth,wght].ttf"],
    "Greek": ["NotoSans[wdth,wght].ttf", "NotoSerif[wdth,wght].ttf"],
    "Arabic": ["NotoNaskhArabic[wght].ttf", "NotoSansArabic[wdth,wght].ttf"],
    "Hebrew": ["NotoSansHebrew[wdth,wght].ttf"],
    "Devanagari": ["NotoSansDevanagari[wdth,wght].ttf"],
    "Thai": ["NotoSansThai[wdth,wght].ttf"],
    "Georgian": ["NotoSansGeorgian[wdth,wght].ttf"],
    "Armenian": ["NotoSansArmenian[wdth,wght].ttf"],
    "Han": ["NotoSansCJK-Regular.ttc", "NotoSerifCJK-Regular.ttc"],
    "Japanese": ["NotoSansCJK-Regular.ttc", "KleeOne-Regular.ttf"],
    "Hangul": ["NotoSansCJK-Regular.ttc", "Gaegu-Regular.ttf"],
}

# Handwriting fonts (Google Fonts, OFL) that have every Turkish letter.
HAND_FONTS_TR = [
    "Caveat[wght].ttf", "Kalam-Regular.ttf", "PatrickHand-Regular.ttf", "ShadowsIntoLightTwo-Regular.ttf",
    "Itim-Regular.ttf", "Pangolin-Regular.ttf", "Sriracha-Regular.ttf", "Mynerve-Regular.ttf",
    "AnnieUseYourTelescope-Regular.ttf", "CaveatBrush-Regular.ttf", "DancingScript[wght].ttf",
    "BadScript-Regular.ttf", "MarckScript-Regular.ttf", "Kalam-Light.ttf",
]
# Extra handwriting fonts for English (no Turkish letters).
HAND_FONTS_EN = HAND_FONTS_TR + [
    "GochiHand-Regular.ttf", "Handlee-Regular.ttf", "ReenieBeanie.ttf", "NothingYouCouldDo.ttf",
    "Delius-Regular.ttf",
]

# Real photos of signs (github.com/JaidedAI/EasyOCR, examples/), text written
# from the photos. (lang, script, text); None where several scripts mix.
SIGNS = {
    "english.png": ("eng", "Latin", "Reduce your risk of coronavirus infection:\nClean hands with soap and water\n"
                    "or alcohol-based hand rub\nCover nose and mouth when coughing and\nsneezing with tissue or "
                    "flexed elbow\nAvoid close contact with anyone with\ncold or flu-like symptoms\nThoroughly cook "
                    "meat and eggs\nNo unprotected contact with live wild\nor farm animals\nWorld Health\nOrganization"),
    "french.jpg": ("fra", "Latin", "Mairie du Ier\nPalais du LOUVRE\nLES ARTS DÉCORATIFS\nMusée du LOUVRE\nThéâtre\n"
                   "du PALAIS-ROYAL"),
    "chinese.jpg": (None, None, "西 愚园路 东\n315 309\nW Yuyuan Rd. E"),
    "japanese.jpg": (None, None, "ポイ捨て禁止!\nNO LITTER\n清潔できれいな港区を\n港区 MINATO CITY"),
    "korean.png": (None, None, "서울 평양\nSeoul Pyeongyang\n56Km 205Km"),
    "thai.jpg": ("tha", "Thai", "เส้นทางลัด\nเพชรบุรี"),
}
