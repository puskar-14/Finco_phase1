from sqlalchemy.orm import Session

from .auth import hash_password
from .database import Category, Transaction, User
from .ml_classifier import classifier, sync_model_metadata

DEFAULT_CATEGORIES = [
    {
        "name": "Food",
        "description": "Restaurants, food delivery apps (Zomato, Swiggy), dhabas, tiffin, cafes",
        "keywords": "zomato,swiggy,eatclub,box8,faasos,behrouz,chaayos,restaurant,cafe,coffee,bakery,bistro,dhaba,udupi,tiffin,mess,haldiram,bikanervala,biryani,cafe coffee day,third wave coffee",
        "is_essential": True,
        "color": "#10b981",
    },
    {
        "name": "Groceries",
        "description": "Quick-commerce groceries, kirana stores, supermarkets, fresh vegetables, dairy & ration",
        "keywords": "kirana,kirana store,general store,provision store,blinkit,zepto,flipkart fresh,flipkart grocery,amazon fresh,amazon pantry,swiggy instamart,instamart,bigbasket,bbnow,jiomart,dmart,reliance fresh,more supermarket,spencer,milkbasket,country delight,licious,freshtohome,grofers,dunzo daily",
        "is_essential": True,
        "color": "#16a34a",
    },
    {
        "name": "Fast Food",
        "description": "Fast food centers, QSR burgers/pizza, pan stalls, street snacks, chai tapri",
        "keywords": "mcdonald,kfc,burger king,domino,pizza hut,subway,chipotle,taco bell,wendy,popeyes,fries,pan stall,paan stall,pan shop,fast food center,fast food,momos,chaat,samosa,vada pav,chai tapri,tea stall,rolls,shawarma",
        "is_essential": False,
        "color": "#f97316",
    },
    {
        "name": "Travel",
        "description": "Ride apps (Uber, Ola, Rapido), flights, trains, metro, petrol pumps & fuel, tolls",
        "keywords": "uber,lyft,ola,rapido,namma yatri,blusmart,indrive,auto,flight,airline,delta,amtrak,irctc,redbus,abhibus,makemytrip,ixigo,indigo,air india,akasa,train,metro,dmrc,bus,fuel,petrol,diesel,bharat petroleum,bpcl,hindustan petroleum,hpcl,indian oil,iocl,jio-bp,nayara,shell,fastag,parking,toll",
        "is_essential": True,
        "color": "#3b82f6",
    },
    {
        "name": "Hotel",
        "description": "Hotels, resorts, Airbnb, lodges, guest houses, room bookings",
        "keywords": "marriott,hilton,hyatt,airbnb,hotel,resort,inn,lodge,oyo,treebo,fabhotel,taj,motel,yatri niwas,zostel,accommodation",
        "is_essential": False,
        "color": "#8b5cf6",
    },
    {
        "name": "Bills",
        "description": "Electricity, water, gas, internet, mobile recharge, DTH, utility bills",
        "keywords": "electricity,bescom,tata power,msedcl,bses,power,water,internet,jio fiber,airtel,broadband,wifi,mobile,recharge,indane,hp gas,bharat gas,insurance,utility,dth,tata play",
        "is_essential": True,
        "color": "#06b6d4",
    },
    {
        "name": "People",
        "description": "Peer-to-peer UPI/bank transfers, family support, friends, splits",
        "keywords": "transfer to,venmo,zelle,upi,gpay,phonepe,paytm,bhim,send money,paid to,friend,mom,dad,bhai,split,reimbursement,paypal send",
        "is_essential": False,
        "color": "#ec4899",
    },
    {
        "name": "Rent",
        "description": "Apartment rent, flat lease, PG rent, housing society maintenance",
        "keywords": "rent,apartment,lease,landlord,owner,residency,housing,pg,hostel,nobroker,maintenance,condo,studio",
        "is_essential": True,
        "color": "#6366f1",
    },
    {
        "name": "Shopping",
        "description": "Online retail, fashion, electronics, home goods (Flipkart, Myntra, Amazon)",
        "keywords": "amazon,walmart,target,flipkart,myntra,ajio,meesho,nykaa,tata cliq,snapdeal,croma,reliance digital,vijay sales,decathlon,zudio,westside,max fashion,pantaloons,lenskart,firstcry,boat,apple store,clothing,shoes,mall,ikea",
        "is_essential": False,
        "color": "#eab308",
    },
    {
        "name": "Healthcare",
        "description": "Pharmacy, chemist, clinic, hospital, dental, lab tests",
        "keywords": "pharmacy,chemist,apollo,medplus,pharmeasy,1mg,netmeds,practo,lal pathlabs,cvs,walgreens,hospital,clinic,doctor,dental,medicine,medical",
        "is_essential": True,
        "color": "#14b8a6",
    },
    {
        "name": "Entertainment",
        "description": "OTT & audio apps (KukuFM, Hotstar, Zee5, Prime, Netflix), movies, concerts, gaming",
        "keywords": "kukufm,kuku fm,hotstar,disney hotstar,jiohotstar,zee5,zee 5,prime,amazon prime,prime video,netflix,sonyliv,sony liv,jiocinema,jio cinema,hoichoi,aha,spotify,gaana,jiosaavn,wynk,pocket fm,audible,youtube premium,apple tv,movie,cinema,pvr,inox,bookmyshow,amc,concert,steam,playstation,game,bowling,wonderla,theme park",
        "is_essential": False,
        "color": "#a855f7",
    },
    {
        "name": "Trade",
        "description": "Stock trading, mutual funds, SIP & brokerage (Groww, Zerodha, Upstox, Angel One, Dhan)",
        "keywords": "groww,nextbillion,zerodha,kite,coin,upstox,angel one,angelone,dhan,indmoney,paytm money,5paisa,motilal oswal,hdfc securities,icici direct,sbi securities,sharekhan,kuvera,et money,smallcase,mutual fund,sip,demat,brokerage,trading,nse,bse,cdsl,nsdl,ipo,stocks",
        "is_essential": False,
        "color": "#0ea5e9",
    },
    {
        "name": "Income",
        "description": "Salary, freelance payouts, dividends, refunds, cashback, interest",
        "keywords": "salary,payroll,freelance,payout,dividend,refund,cashback,interest,bonus,deposit",
        "is_essential": True,
        "color": "#22c55e",
    },
]


MIGRATED_KEYWORDS = {
    "Food": {"blinkit", "zepto", "dmart", "instamart", "grocery", "kirana"},
    "Fast Food": {"zomato", "swiggy"},
    "Bills": {"netflix", "spotify", "hotstar"},
}


def seed_database(db: Session) -> None:
    # Seed or refresh default category keywords
    existing_by_name = {c.name: c for c in db.query(Category).all()}
    for cat_data in DEFAULT_CATEGORIES:
        existing = existing_by_name.get(cat_data["name"])
        if not existing:
            db.add(Category(**cat_data))
        else:
            # Prune keywords migrated to more specific categories and merge new defaults
            pruned = MIGRATED_KEYWORDS.get(cat_data["name"], set())
            cur_kws = [
                k.strip()
                for k in (existing.keywords or "").split(",")
                if k.strip() and k.strip().lower() not in pruned
            ]
            cur_set = {k.lower() for k in cur_kws}
            for kw in cat_data["keywords"].split(","):
                kw_clean = kw.strip()
                if kw_clean and kw_clean.lower() not in cur_set:
                    cur_kws.append(kw_clean)
                    cur_set.add(kw_clean.lower())
            existing.keywords = ",".join(cur_kws)
    db.commit()

    # Seed Super Admin, Admin, and standard User accounts if missing
    super_admin = db.query(User).filter(User.email == "finco@superadmin.in").first()
    if not super_admin:
        super_admin = User(
            email="finco@superadmin.in",
            full_name="Finco Super Admin",
            password_hash=hash_password("SuperAdmin123"),
            role="super_admin",
            monthly_income_override=15000.0,
            existing_monthly_emi=0.0,
            is_active=True,
        )
        db.add(super_admin)
    else:
        if super_admin.role != "super_admin":
            super_admin.role = "super_admin"
        if not super_admin.is_active:
            super_admin.is_active = True

    admin = db.query(User).filter(User.email == "admin@finai.local").first()
    if not admin:
        admin = User(
            email="admin@finai.local",
            full_name="System Administrator",
            password_hash=hash_password("admin123"),
            role="admin",
            monthly_income_override=12000.0,
            existing_monthly_emi=0.0,
        )
        db.add(admin)

    demo_user = db.query(User).filter(User.email == "user@finai.local").first()
    if not demo_user:
        demo_user = User(
            email="user@finai.local",
            full_name="Aarav Mehta",
            password_hash=hash_password("user123"),
            role="user",
            monthly_income_override=None,
            existing_monthly_emi=0.0,
        )
        db.add(demo_user)

    db.commit()

    # Load pre-trained ML model first to avoid querying all transactions on cold startup
    info = classifier.load_cached()
    if info is None:
        categories = db.query(Category).all()
        feedback_txs = (
            db.query(Transaction)
            .filter(Transaction.classification_source.in_(["user_classified", "admin_rule"]))
            .all()
        )
        info = classifier.load_or_train(categories, feedback_txs)
    from .database import MLModelMetadata

    if db.query(MLModelMetadata).count() == 0:
        sync_model_metadata(db, info)
