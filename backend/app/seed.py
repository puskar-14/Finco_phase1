from sqlalchemy.orm import Session

from .auth import hash_password
from .database import Category, Transaction, User
from .ml_classifier import classifier, sync_model_metadata

DEFAULT_CATEGORIES = [
    {
        "name": "Food",
        "description": "Groceries, dhabas, tiffin, kirana, supermarkets, restaurants, cafes",
        "keywords": "grocery,supermarket,whole foods,trader joe,restaurant,cafe,coffee,bakery,produce,bistro,dhaba,kirana,dmart,blinkit,zepto,udupi,tiffin,mess,haldiram,bikanervala,biryani",
        "is_essential": True,
        "color": "#10b981",
    },
    {
        "name": "Fast Food",
        "description": "Fast food centers, pan stalls, street snacks, burgers, pizza, chai tapri",
        "keywords": "mcdonald,kfc,burger king,domino,pizza hut,subway,chipotle,taco bell,wendy,popeyes,fries,pan stall,paan stall,pan shop,fast food center,fast food,momos,chaat,samosa,vada pav,chai tapri,tea stall,zomato,swiggy,rolls,shawarma",
        "is_essential": False,
        "color": "#f97316",
    },
    {
        "name": "Travel",
        "description": "Flights, trains, metro, rideshare, cabs, auto, fuel, tolls",
        "keywords": "uber,lyft,ola,rapido,namma yatri,auto,flight,airline,delta,amtrak,irctc,redbus,train,metro,dmrc,bus,fuel,petrol,indian oil,hpcl,fastag,parking,toll",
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
        "description": "Electricity, water, gas, internet, mobile recharge, DTH, subscriptions",
        "keywords": "electricity,bescom,tata power,msedcl,bses,power,water,internet,jio fiber,airtel,broadband,wifi,mobile,recharge,indane,hp gas,bharat gas,netflix,spotify,hotstar,insurance,utility",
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
        "description": "Online retail, clothing, electronics, home goods",
        "keywords": "amazon,walmart,target,flipkart,myntra,ajio,meesho,croma,nykaa,decathlon,apple store,clothing,shoes,mall,ikea",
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
        "description": "Movies, multiplex, concerts, gaming, events, leisure",
        "keywords": "movie,cinema,pvr,inox,bookmyshow,amc,concert,steam,playstation,game,bowling,wonderla,theme park",
        "is_essential": False,
        "color": "#a855f7",
    },
    {
        "name": "Income",
        "description": "Salary, freelance payouts, dividends, refunds, cashback, interest",
        "keywords": "salary,payroll,freelance,payout,dividend,refund,cashback,interest,bonus,deposit",
        "is_essential": True,
        "color": "#22c55e",
    },
]


def seed_database(db: Session) -> None:
    # Seed or refresh default category keywords
    existing_by_name = {c.name: c for c in db.query(Category).all()}
    for cat_data in DEFAULT_CATEGORIES:
        existing = existing_by_name.get(cat_data["name"])
        if not existing:
            db.add(Category(**cat_data))
        else:
            # Merge any new default keywords without wiping admin-added custom ones
            cur_kws = [k.strip() for k in (existing.keywords or "").split(",") if k.strip()]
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
