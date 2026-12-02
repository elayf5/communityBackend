"""Create tables (if missing) and load the sample bilingual menu.

    python -m app.seed               # tables + sample data (only if there are no products yet)
    python -m app.seed --tables-only
"""

import argparse
from decimal import Decimal

from sqlalchemy import select

from . import models  # noqa: F401  (registers the tables)
from .database import Base, SessionLocal, engine
from .models import Caffeine, Category, Origin, Product, ProductType

CATEGORIES = [
    {"slug": "tea", "name_en": "Tea", "name_he": "תה"},
    {"slug": "coffee", "name_en": "Coffee", "name_he": "קפה"},
]

T, C = ProductType, Caffeine

# (category, origin, region, type, caffeine, price, size, featured, stock,
#  name_en, name_he, desc_en, desc_he, notes_en, notes_he, brew_en, brew_he)
PRODUCTS = [
    ("tea", Origin.india, "Assam", T.black, C.high, "42.00", "100g", True, 40,
     "Assam Black", "אסאם שחור",
     "A bold, malty black tea from the Brahmaputra valley, great with milk.",
     "תה שחור עוצמתי ומלטי מעמק הברהמפוטרה, מצוין עם חלב.",
     "Malt, honey, dark toast", "מאלט, דבש וטוסט כהה",
     "95-100°C, 3-4 min", "95-100 מעלות, 3-4 דקות"),
    ("tea", Origin.india, "Darjeeling", T.black, C.medium, "68.00", "50g", False, 25,
     "Darjeeling First Flush", "דרג'ילינג פירסט פלאש",
     "A delicate spring harvest, light-bodied and floral.",
     "קטיף אביב עדין, קליל ופרחוני.",
     "Muscatel, orchid, fresh greens", "מוסקט, סחלב וירקרק רענן",
     "85-90°C, 3 min", "85-90 מעלות, 3 דקות"),
    ("tea", Origin.india, "Assam", T.blend, C.high, "38.00", "150g", True, 50,
     "Masala Chai", "מסאלה צ'אי",
     "Strong Assam tea with cardamom, cinnamon, ginger and clove.",
     "תה אסאם חזק עם הל, קינמון, ג'ינג'ר וציפורן.",
     "Warm spices, creamy, sweet finish", "תבלינים חמימים, קרמי וסיום מתוק",
     "Simmer 5 min in milk and water", "מבשלים 5 דקות בחלב ומים",),
    ("tea", Origin.india, "Nilgiri", T.green, C.medium, "45.00", "100g", False, 30,
     "Nilgiri Green", "נילגירי ירוק",
     "A smooth green tea from the Blue Mountains of southern India.",
     "תה ירוק רך מהרי נילגירי שבדרום הודו.",
     "Fresh grass, citrus, gentle sweetness", "עשב רענן, הדרים ומתיקות עדינה",
     "75-80°C, 2-3 min", "75-80 מעלות, 2-3 דקות"),
    ("tea", Origin.china, "Hangzhou, Zhejiang", T.green, C.medium, "72.00", "100g", True, 30,
     "Dragon Well (Longjing)", "לונג ג'ינג (באר הדרקון)",
     "Classic pan-fired green tea with flat leaves and a clean taste.",
     "תה ירוק קלאסי שנצלה בווק, עלים שטוחים וטעם נקי.",
     "Toasted chestnut, fresh peas, sweet finish", "ערמונים קלויים, אפונה טרייה וסיום מתוק",
     "75-80°C, 2 min", "75-80 מעלות, 2 דקות"),
    ("tea", Origin.china, "Anxi, Fujian", T.oolong, C.medium, "85.00", "100g", False, 25,
     "Tie Guan Yin Oolong", "טיה גואן יין אולונג",
     "A rolled oolong known for its floral aroma and layered flavor.",
     "אולונג מגולגל הידוע בניחוחו הפרחוני ובטעם רב-שכבתי.",
     "Orchid, cream, light roast", "סחלב, שמנת וקלייה קלה",
     "90-95°C, 3 min, several infusions", "90-95 מעלות, 3 דקות, כמה החדרות"),
    ("tea", Origin.china, "Yunnan", T.pu_erh, C.medium, "120.00", "200g", False, 15,
     "Aged Pu-erh Cake", "פו-אר מיושן (עוגה)",
     "A fermented tea pressed into a cake and aged for depth.",
     "תה מותסס שנדחס לעוגה ויושן לעומק טעם.",
     "Earth, wood, dried fruit", "אדמה, עץ ופירות יבשים",
     "95-100°C, rinse first, 30-60 sec per infusion", "95-100 מעלות, שוטפים תחילה, 30-60 שניות להחדרה"),
    ("tea", Origin.china, "Fuding, Fujian", T.white, C.low, "140.00", "50g", False, 12,
     "Silver Needle White", "מחט הכסף (תה לבן)",
     "A rare white tea made only from silvery young buds.",
     "תה לבן נדיר העשוי מניצנים צעירים וכסופים בלבד.",
     "Honeydew, hay, soft floral", "מלון דבש, חציר ופריחה רכה",
     "80°C, 3-4 min", "80 מעלות, 3-4 דקות"),
    ("tea", Origin.vietnam, "Hanoi", T.green, C.medium, "78.00", "100g", True, 20,
     "Lotus-Scented Green Tea", "תה ירוק בניחוח לוטוס",
     "Green tea scented overnight with fresh lotus blossoms.",
     "תה ירוק שמתבשם לילה שלם בפרחי לוטוס טריים.",
     "Floral, soft, lightly sweet", "פרחוני, רך ומתוק קלות",
     "75-80°C, 2-3 min", "75-80 מעלות, 2-3 דקות"),
    ("tea", Origin.vietnam, "Ha Giang", T.green, C.medium, "90.00", "100g", False, 15,
     "Shan Tuyet Snow Tea", "שאן טואט (תה שלג)",
     "Tea from ancient wild trees in Vietnam's northern mountains.",
     "תה מעצים עתיקים בהרי צפון וייטנאם.",
     "Mineral, honey, fresh herbs", "מינרלי, דבש ועשבי תיבול טריים",
     "80-85°C, 2-3 min", "80-85 מעלות, 2-3 דקות"),
    ("coffee", Origin.vietnam, "Dak Lak", T.coffee_beans, C.high, "55.00", "250g", False, 40,
     "Robusta Dak Lak Beans", "פולי רובוסטה דאק לאק",
     "Strong Vietnamese robusta, perfect for phin drip and iced coffee.",
     "רובוסטה וייטנאמית חזקה, מושלמת לפילטר פין ולקפה קר.",
     "Dark chocolate, nuts, full body", "שוקולד מריר, אגוזים וגוף מלא",
     "Phin filter, 4-5 min drip; try with condensed milk", "פילטר פין, טפטוף 4-5 דקות; נסו עם חלב מרוכז"),
    ("coffee", Origin.vietnam, "Da Lat", T.coffee_beans, C.high, "68.00", "250g", True, 30,
     "Arabica Da Lat Beans", "פולי ערביקה דא לאט",
     "Highland-grown arabica with a bright, clean cup.",
     "ערביקה מהרמות הגבוהות עם כוס בהירה ונקייה.",
     "Caramel, red fruit, mild acidity", "קרמל, פירות אדומים וחמיצות עדינה",
     "V60 or French press, 92-96°C", "V60 או פרנץ' פרס, 92-96 מעלות"),
    ("coffee", Origin.europe, "Italy", T.coffee_beans, C.high, "62.00", "250g", False, 35,
     "Italian-Style Espresso Blend", "תערובת אספרסו בסגנון איטלקי",
     "A dark-roasted blend built for rich espresso with thick crema.",
     "תערובת קלייה כהה לאספרסו עשיר עם קרמה סמיכה.",
     "Cocoa, roasted almond, syrupy body", "קקאו, שקד קלוי וגוף סירופי",
     "Espresso, 9 bar, 25-30 sec", "אספרסו, 9 בר, 25-30 שניות"),
    ("tea", Origin.europe, "", T.herbal, C.none, "34.00", "80g", False, 45,
     "Chamomile & Mint", "קמומיל ונענע",
     "A caffeine-free herbal blend to unwind in the evening.",
     "תערובת עשבי תיבול נטולת קפאין להרגעה בערב.",
     "Apple-honey, cool mint", "תפוח-דבש ונענע מרעננת",
     "100°C, 5-7 min", "100 מעלות, 5-7 דקות"),
    ("tea", Origin.europe, "England", T.blend, C.medium, "40.00", "100g", False, 40,
     "Earl Grey", "ארל גריי",
     "Black tea scented with bergamot, a British classic.",
     "תה שחור בניחוח ברגמוט, קלאסיקה בריטית.",
     "Bergamot, citrus zest, smooth malt", "ברגמוט, קליפת הדרים ומאלט רך",
     "95°C, 3-4 min", "95 מעלות, 3-4 דקות"),
]


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Product.id).limit(1)) is not None:
            print("Products already exist - skipping sample data.")
            return

        categories = {}
        for data in CATEGORIES:
            existing = db.scalar(select(Category).where(Category.slug == data["slug"]))
            categories[data["slug"]] = existing or Category(**data)
            db.add(categories[data["slug"]])
        db.flush()

        for (cat, origin, region, ptype, caffeine, price, size, featured, stock,
             name_en, name_he, desc_en, desc_he, notes_en, notes_he, brew_en, brew_he) in PRODUCTS:
            db.add(
                Product(
                    category_id=categories[cat].id,
                    origin_country=origin,
                    region=region,
                    type=ptype,
                    caffeine_level=caffeine,
                    price=Decimal(price),
                    size_label=size,
                    is_featured=featured,
                    stock_quantity=stock,
                    name_en=name_en,
                    name_he=name_he,
                    description_en=desc_en,
                    description_he=desc_he,
                    tasting_notes_en=notes_en,
                    tasting_notes_he=notes_he,
                    brewing_guide_en=brew_en,
                    brewing_guide_he=brew_he,
                )
            )
        db.commit()
        print(f"Seeded {len(CATEGORIES)} categories and {len(PRODUCTS)} products.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tables-only", action="store_true")
    args = parser.parse_args()

    Base.metadata.create_all(engine)
    print("Tables are ready.")
    if not args.tables_only:
        seed()
