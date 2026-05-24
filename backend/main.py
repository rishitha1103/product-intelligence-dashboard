"""
Product Intelligence Dashboard - Backend API
FastAPI application with in-memory + JSON-persisted storage
"""

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import uuid, csv, io, json, random, os, time
from datetime import datetime

app = FastAPI(
    title="Product Intelligence Dashboard API",
    description="Backend for Flipkart seller listing validation, competitor pricing & alerts.",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── In-memory stores ─────────────────────────────────────────────────────────
jobs: Dict[str, dict] = {}
products: Dict[str, dict] = {}
competitor_prices: Dict[str, list] = {}
price_history: Dict[str, list] = {}
alerts: list = []
DATA_FILE = "data_store.json"

def save_state():
    try:
        with open(DATA_FILE, "w") as f:
            json.dump({"jobs": jobs, "products": products,
                       "competitor_prices": competitor_prices,
                       "price_history": price_history, "alerts": alerts}, f, default=str)
    except Exception:
        pass

def load_state():
    global jobs, products, competitor_prices, price_history, alerts
    if os.path.exists(DATA_FILE):
        try:
            data = json.load(open(DATA_FILE))
            jobs = data.get("jobs", {}); products = data.get("products", {})
            competitor_prices = data.get("competitor_prices", {})
            price_history = data.get("price_history", {}); alerts = data.get("alerts", [])
        except Exception:
            pass

load_state()

# ── Helpers ───────────────────────────────────────────────────────────────────
def now_iso(): return datetime.utcnow().isoformat() + "Z"

def make_job(job_type: str, metadata: dict = None) -> dict:
    jid = str(uuid.uuid4())
    job = {"job_id": jid, "type": job_type, "status": "PENDING", "progress": 0,
           "started_at": now_iso(), "completed_at": None, "error": None,
           "metadata": metadata or {}, "failed_rows": []}
    jobs[jid] = job
    return job

def push_alert(sku_id, severity, alert_type, message):
    alerts.append({"alert_id": str(uuid.uuid4()), "sku_id": sku_id,
                   "severity": severity, "type": alert_type, "message": message,
                   "created_at": now_iso(), "is_read": False})

def _pos_num(val):
    try: return float(val) > 0
    except: return False

# ── Validation Rules ──────────────────────────────────────────────────────────
RULES = [
    {"key":"missing_title","severity":"HIGH","check":lambda p: not p.get("product_title"),"message":"Product title is missing.","fix":"Add a clear descriptive product title."},
    {"key":"short_title","severity":"MEDIUM","check":lambda p: bool(p.get("product_title")) and len(str(p["product_title"]).split())<3,"message":"Title is too short (under 3 words).","fix":"Include brand, type, color, gender or material."},
    {"key":"missing_brand","severity":"MEDIUM","check":lambda p: not p.get("brand"),"message":"Brand is missing.","fix":"Add brand name or mark as Unbranded."},
    {"key":"invalid_price","severity":"HIGH","check":lambda p: not _pos_num(p.get("price")),"message":"Selling price is missing or invalid.","fix":"Ensure price is a positive number."},
    {"key":"mrp_lt_price","severity":"HIGH","check":lambda p: _pos_num(p.get("price")) and _pos_num(p.get("mrp")) and float(p["mrp"])<float(p["price"]),"message":"MRP is lower than selling price.","fix":"Correct MRP or selling price so MRP >= price."},
    {"key":"missing_image","severity":"HIGH","check":lambda p: not p.get("image_url"),"message":"Product image URL is missing.","fix":"Add at least one product image URL."},
    {"key":"broken_image","severity":"MEDIUM","check":lambda p: bool(p.get("image_url")) and not str(p["image_url"]).startswith(("http://","https://")),"message":"Image URL is not a valid http/https URL.","fix":"Replace with an accessible https:// image URL."},
    {"key":"weak_desc","severity":"LOW","check":lambda p: not p.get("description") or len(str(p.get("description","")))<30,"message":"Description is missing or too short.","fix":"Add detailed product features, specs and use cases."},
    {"key":"missing_attrs","severity":"MEDIUM","check":lambda p: not any([p.get("color"),p.get("size"),p.get("material")]),"message":"Key attributes (color/size/material) are all missing.","fix":"Add color, size, material, gender or category attributes."},
    {"key":"out_of_stock","severity":"LOW","check":lambda p: str(p.get("availability","")).lower()=="out_of_stock","message":"Product is out of stock.","fix":"Restock or flag for operations review."},
    {"key":"missing_category","severity":"MEDIUM","check":lambda p: not p.get("category"),"message":"Product category is missing.","fix":"Assign the correct category for discoverability."},
]

def validate_product(p):
    issues = []
    for r in RULES:
        try:
            if r["check"](p):
                issues.append({"issue_id":str(uuid.uuid4()),"sku_id":p.get("sku_id"),"key":r["key"],"severity":r["severity"],"message":r["message"],"suggested_fix":r["fix"]})
        except: pass
    return issues

def quality_score(issues):
    score = 100
    for i in issues: score -= {"HIGH":25,"MEDIUM":10,"LOW":5}.get(i["severity"],0)
    return max(0, score)

# ── Title Enhancement ──────────────────────────────────────────────────────────
KW_MAP = {
    "shoes":["running shoes","sports shoes","casual footwear","lightweight footwear"],
    "dress":["women dress","fashion dress","party wear","casual dress"],
    "bag":["handbag","fashion bag","everyday bag","stylish bag"],
    "shirt":["casual shirt","men shirt","formal shirt","cotton shirt"],
    "watch":["wrist watch","analog watch","luxury watch","smart watch"],
    "phone":["smartphone","android phone","touchscreen phone","mobile phone"],
    "laptop":["laptop computer","portable laptop","gaming laptop","ultrabook"],
    "default":["buy online","best quality","top rated","trending"],
}

def enhance_title(p):
    title = p.get("product_title","")
    brand = p.get("brand",""); color = p.get("color","")
    material = p.get("material",""); category = str(p.get("category","")).lower()
    attrs = {}
    if brand: attrs["Brand"] = brand
    if color: attrs["Color"] = color
    if p.get("size"): attrs["Size"] = p["size"]
    if material: attrs["Material"] = material
    if category: attrs["Category"] = category.title()
    kws = next((v[:3] for k,v in KW_MAP.items() if k in category or k in title.lower()), KW_MAP["default"][:3])
    parts = []
    if brand and brand.lower() not in title.lower(): parts.append(brand)
    if color and color.lower() not in title.lower(): parts.append(color)
    parts.append(title)
    if material and material.lower() not in title.lower(): parts.append(f"with {material} material")
    enhanced = " ".join(parts).strip()
    added = [x for x in [brand,color,material] if x and x.lower() not in title.lower()]
    reason = f"Added {', '.join(added)} to improve search visibility." if added else "Title retained; no additional attributes available."
    return {"original_title":title,"attributes":attrs,"suggested_keywords":kws,"enhanced_title":enhanced,"reason":reason}

# ── Competitor Analysis ────────────────────────────────────────────────────────
def analyze_prices(sku_id, our_price):
    recs = competitor_prices.get(sku_id,[])
    prices = [float(r["competitor_price"]) for r in recs if _pos_num(r.get("competitor_price"))]
    if not prices: return None
    lowest = min(prices); highest = max(prices); avg = round(sum(prices)/len(prices),2)
    gap = round(our_price - lowest, 2)
    pct = round((gap/lowest)*100,2) if lowest else 0
    if pct > 10: action = "REDUCE_PRICE — Our price is >10% above the cheapest competitor."
    elif pct < -10: action = "OPPORTUNITY — Our price is significantly lower than competitors."
    else: action = "HOLD — Price within 10% of lowest competitor. Monitor regularly."
    return {"sku_id":sku_id,"our_price":our_price,"lowest":lowest,"highest":highest,"average":avg,"gap":gap,"pct_diff":pct,"recommended_action":action,"records":recs}

def price_alerts(sku_id, our_price):
    a = analyze_prices(sku_id, our_price)
    if a and a["pct_diff"] > 10:
        push_alert(sku_id,"HIGH","PRICE_UNCOMPETITIVE",f"SKU {sku_id}: Flipkart price ₹{our_price} is {a['pct_diff']}% above lowest competitor ₹{a['lowest']}.")

# ── Mock Video Extraction ─────────────────────────────────────────────────────
MOCK_EXTRACTS = [
    {"product_title":"Nike Blue Lightweight Running Shoes","brand":"Nike","category":"Shoes","color":"Blue","material":"Mesh","size":"UK 9","description":"High-performance running shoes with breathable mesh upper and cushioned sole for maximum comfort.","price":"3999","mrp":"4999","availability":"in_stock","image_url":"https://example.com/nike-shoes.jpg"},
    {"product_title":"Red Floral Zara Dress","brand":"Zara","category":"Dresses","color":"Red","material":"Cotton","size":"M","description":"Elegant floral dress for parties and casual outings with a flattering fit.","price":"1799","mrp":"2499","availability":"in_stock","image_url":"https://example.com/red-dress.jpg"},
    {"product_title":"Puma Sports Backpack","brand":"Puma","category":"Bags","color":"Black","material":"Polyester","size":"30L","description":"Durable sports backpack with multiple compartments for gym and daily use.","price":"1299","mrp":"1799","availability":"in_stock","image_url":"https://example.com/puma-bag.jpg"},
]

def mock_extract():
    base = random.choice(MOCK_EXTRACTS).copy()
    for f in random.sample(["color","material","size","description","image_url"], k=random.randint(0,2)):
        base.pop(f,None)
    return base

# ── Background Workers ────────────────────────────────────────────────────────
def _video_worker(job_id, enhance_flag, filename):
    j = jobs[job_id]
    try:
        j["status"]="RUNNING"; j["progress"]=10; save_state()
        time.sleep(1.5)
        j["progress"]=45
        extracted = mock_extract()
        sku_id = "VID-"+str(uuid.uuid4())[:8].upper()
        extracted.update({"sku_id":sku_id,"source":"video","enhance_title":enhance_flag})
        extracted["issues"] = validate_product(extracted)
        extracted["quality_score"] = quality_score(extracted["issues"])
        if enhance_flag: extracted["title_enhancement"] = enhance_title(extracted)
        products[sku_id] = extracted
        j["progress"]=80
        for issue in extracted["issues"]:
            push_alert(sku_id, issue["severity"], "LISTING_ISSUE", f"SKU {sku_id}: {issue['message']}")
        if _pos_num(extracted.get("price")): price_alerts(sku_id, float(extracted["price"]))
        j.update({"status":"COMPLETED","progress":100,"completed_at":now_iso()})
        j["metadata"]["sku_id"] = sku_id
    except Exception as e:
        j.update({"status":"FAILED","error":str(e),"completed_at":now_iso()})
    save_state()

def _csv_worker(job_id, csv_text):
    j = jobs[job_id]
    try:
        j["status"]="RUNNING"; j["progress"]=10; save_state()
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        if not rows:
            j.update({"status":"FAILED","error":"CSV is empty","completed_at":now_iso()}); save_state(); return
        seen = set(); failed = []; processed = []
        for i,row in enumerate(rows):
            j["progress"] = int(10+(i/len(rows))*80)
            sku = row.get("sku_id","").strip() or "CSV-"+str(uuid.uuid4())[:8].upper()
            row["sku_id"] = sku
            if sku in seen:
                row["issues"]=[{"issue_id":str(uuid.uuid4()),"sku_id":sku,"key":"duplicate_sku","severity":"HIGH","message":"Duplicate SKU.","suggested_fix":"Keep SKU IDs unique."}]
                row["quality_score"]=0
                failed.append({"row":i+2,"sku_id":sku,"error":"Duplicate SKU"})
            else:
                seen.add(sku)
                row["issues"] = validate_product(row); row["quality_score"] = quality_score(row["issues"]); row["source"]="csv"
                products[sku] = row; processed.append(sku)
                for issue in row["issues"]: push_alert(sku,issue["severity"],"LISTING_ISSUE",f"SKU {sku}: {issue['message']}")
                if _pos_num(row.get("price")): price_alerts(sku, float(row["price"]))
        status = "COMPLETED" if not failed else "PARTIALLY_COMPLETED"
        j.update({"status":status,"progress":100,"completed_at":now_iso(),"failed_rows":failed})
        j["metadata"].update({"processed":len(processed),"failed":len(failed)})
    except Exception as e:
        j.update({"status":"FAILED","error":str(e),"completed_at":now_iso()})
    save_state()

def _refresh_worker(job_id):
    j = jobs[job_id]
    try:
        j["status"]="RUNNING"; j["progress"]=10; save_state()
        skus = list(competitor_prices.keys())
        if not skus:
            j.update({"status":"COMPLETED","progress":100,"completed_at":now_iso(),"metadata":{"message":"No prices to refresh."}}); save_state(); return
        for i,sku in enumerate(skus):
            j["progress"] = int(10+(i/len(skus))*80)
            if sku not in price_history: price_history[sku]=[]
            price_history[sku].append({"snapshot_at":now_iso(),"records":[r.copy() for r in competitor_prices[sku]]})
            for r in competitor_prices[sku]:
                old = float(r.get("competitor_price",0))
                var = random.uniform(-0.05,0.05)
                r["competitor_price"] = round(old*(1+var),2); r["last_checked_at"]=now_iso()
                if var < -0.03: push_alert(sku,"MEDIUM","PRICE_DROP",f"SKU {sku}: {r['platform']} price dropped ₹{old}→₹{r['competitor_price']}.")
            prod = products.get(sku,{})
            if _pos_num(prod.get("price")): price_alerts(sku, float(prod["price"]))
        j.update({"status":"COMPLETED","progress":100,"completed_at":now_iso(),"metadata":{"updated_skus":skus}})
    except Exception as e:
        j.update({"status":"FAILED","error":str(e),"completed_at":now_iso()})
    save_state()

def _comp_csv_worker(job_id, csv_text):
    j = jobs[job_id]
    try:
        j["status"]="RUNNING"; j["progress"]=20; save_state()
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        if not rows:
            j.update({"status":"FAILED","error":"Competitor CSV empty","completed_at":now_iso()}); save_state(); return
        for row in rows:
            sku = row.get("sku_id","").strip()
            if not sku: continue
            if sku not in competitor_prices: competitor_prices[sku]=[]
            exist = next((r for r in competitor_prices[sku] if r.get("platform")==row.get("platform")),None)
            if exist: exist.update(row)
            else: competitor_prices[sku].append(row)
            prod = products.get(sku,{})
            if _pos_num(prod.get("price")): price_alerts(sku, float(prod["price"]))
        j.update({"status":"COMPLETED","progress":100,"completed_at":now_iso(),"metadata":{"rows":len(rows)}})
    except Exception as e:
        j.update({"status":"FAILED","error":str(e),"completed_at":now_iso()})
    save_state()

# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
def root(): return {"message":"Product Intelligence Dashboard API","docs":"/docs","version":"1.0.0"}

@app.get("/health", tags=["Health"])
def health(): return {"status":"ok","products":len(products),"alerts":len(alerts),"jobs":len(jobs)}

@app.post("/upload-video", tags=["Ingestion"])
async def upload_video(background_tasks: BackgroundTasks, file: UploadFile=File(...), enhance_title: str=Form("false")):
    flag = enhance_title.lower() in ("true","yes","1")
    j = make_job("VIDEO_EXTRACTION",{"filename":file.filename,"enhance_title":flag})
    background_tasks.add_task(_video_worker, j["job_id"], flag, file.filename)
    save_state()
    return {"job_id":j["job_id"],"status":j["status"],"message":"Video received. Processing started."}

@app.post("/upload-products-csv", tags=["Ingestion"])
async def upload_products_csv(background_tasks: BackgroundTasks, file: UploadFile=File(...)):
    content = await file.read()
    text = content.decode("utf-8", errors="replace")
    j = make_job("CSV_INGESTION",{"filename":file.filename})
    background_tasks.add_task(_csv_worker, j["job_id"], text)
    save_state()
    return {"job_id":j["job_id"],"status":j["status"],"message":"CSV received. Processing started."}

@app.get("/jobs", tags=["Jobs"])
def list_jobs():
    return {"jobs":sorted(jobs.values(),key=lambda x:x.get("started_at",""),reverse=True),"total":len(jobs)}

@app.get("/jobs/{job_id}", tags=["Jobs"])
def get_job(job_id: str):
    j = jobs.get(job_id)
    if not j: raise HTTPException(404,"Job not found")
    return j

@app.get("/products", tags=["Products"])
def list_products(severity: Optional[str]=None, category: Optional[str]=None, has_alerts: Optional[bool]=None):
    res = list(products.values())
    if category: res=[p for p in res if str(p.get("category","")).lower()==category.lower()]
    if severity: res=[p for p in res if any(i["severity"]==severity.upper() for i in p.get("issues",[]))]
    if has_alerts is not None:
        alert_skus={a["sku_id"] for a in alerts}
        res=[p for p in res if (p.get("sku_id") in alert_skus)==has_alerts]
    enriched=[]
    for p in res:
        item=p.copy()
        if _pos_num(p.get("price")): item["price_analysis"]=analyze_prices(p["sku_id"],float(p["price"]))
        enriched.append(item)
    return {"products":enriched,"total":len(enriched)}

@app.get("/products/{sku_id}", tags=["Products"])
def get_product(sku_id: str):
    p = products.get(sku_id)
    if not p: raise HTTPException(404,"Product not found")
    r=p.copy()
    if _pos_num(p.get("price")): r["price_analysis"]=analyze_prices(sku_id,float(p["price"]))
    r["price_history"]=price_history.get(sku_id,[])
    return r

@app.put("/products/{sku_id}", tags=["Products"])
def update_product(sku_id: str, updates: Dict[str,Any]):
    p=products.get(sku_id)
    if not p: raise HTTPException(404,"Product not found")
    p.update(updates); p["issues"]=validate_product(p); p["quality_score"]=quality_score(p["issues"])
    if _pos_num(p.get("price")): price_alerts(sku_id,float(p["price"]))
    save_state(); return p

@app.get("/dashboard/quality-summary", tags=["Dashboard"])
def quality_summary():
    all_p=list(products.values()); total=len(all_p)
    if not total: return {"total_products":0,"message":"No products yet. Upload a video or CSV."}
    all_i=[i for p in all_p for i in p.get("issues",[])]
    cats={}
    for p in all_p: cats[p.get("category","Uncategorized")]=cats.get(p.get("category","Uncategorized"),0)+1
    return {
        "total_products":total,
        "issue_counts":{"HIGH":sum(1 for i in all_i if i["severity"]=="HIGH"),"MEDIUM":sum(1 for i in all_i if i["severity"]=="MEDIUM"),"LOW":sum(1 for i in all_i if i["severity"]=="LOW"),"total":len(all_i)},
        "missing_image_count":sum(1 for p in all_p if not p.get("image_url")),
        "invalid_price_count":sum(1 for p in all_p if not _pos_num(p.get("price"))),
        "out_of_stock_count":sum(1 for p in all_p if str(p.get("availability","")).lower()=="out_of_stock"),
        "weak_listing_count":sum(1 for p in all_p if p.get("quality_score",100)<60),
        "average_quality_score":round(sum(p.get("quality_score",0) for p in all_p)/total,1),
        "products_by_category":cats,
        "alert_count":len(alerts),
        "unread_alerts":sum(1 for a in alerts if not a["is_read"]),
    }

@app.get("/products/{sku_id}/issues", tags=["Products"])
def get_issues(sku_id: str):
    p=products.get(sku_id)
    if not p: raise HTTPException(404,"Product not found")
    return {"sku_id":sku_id,"issues":p.get("issues",[]),"quality_score":p.get("quality_score",100)}

@app.post("/products/{sku_id}/enhance-title", tags=["Products"])
def enhance_product_title(sku_id: str):
    p=products.get(sku_id)
    if not p: raise HTTPException(404,"Product not found")
    result=enhance_title(p); p["title_enhancement"]=result; save_state(); return result

@app.post("/competitor-prices/upload", tags=["Competitor Prices"])
async def upload_competitor_prices(background_tasks: BackgroundTasks, file: UploadFile=File(...)):
    content=await file.read(); text=content.decode("utf-8",errors="replace")
    j=make_job("COMPETITOR_CSV",{"filename":file.filename})
    background_tasks.add_task(_comp_csv_worker,j["job_id"],text); save_state()
    return {"job_id":j["job_id"],"status":j["status"],"message":"Competitor price CSV received."}

class CompEntry(BaseModel):
    sku_id: str; platform: str; competitor_price: float
    product_name: Optional[str]=None; competitor_url: Optional[str]=None; currency: str="INR"

@app.post("/competitor-prices/manual", tags=["Competitor Prices"])
def manual_competitor_price(e: CompEntry):
    if e.sku_id not in competitor_prices: competitor_prices[e.sku_id]=[]
    rec={"sku_id":e.sku_id,"platform":e.platform,"competitor_price":e.competitor_price,"product_name":e.product_name or "","competitor_url":e.competitor_url or "","currency":e.currency,"last_checked_at":now_iso()}
    exist=next((r for r in competitor_prices[e.sku_id] if r.get("platform")==e.platform),None)
    if exist: exist.update(rec)
    else: competitor_prices[e.sku_id].append(rec)
    prod=products.get(e.sku_id,{})
    if _pos_num(prod.get("price")): price_alerts(e.sku_id,float(prod["price"]))
    save_state(); return {"message":"Added","record":rec}

@app.post("/competitor-prices/refresh", tags=["Competitor Prices"])
def refresh_prices(background_tasks: BackgroundTasks):
    j=make_job("COMPETITOR_REFRESH",{})
    background_tasks.add_task(_refresh_worker,j["job_id"]); save_state()
    return {"job_id":j["job_id"],"status":j["status"],"message":"Price refresh started."}

@app.get("/products/{sku_id}/competitor-prices", tags=["Competitor Prices"])
def get_comp_prices(sku_id: str):
    p=products.get(sku_id)
    if not p: raise HTTPException(404,"Product not found")
    recs=competitor_prices.get(sku_id,[])
    our=float(p["price"]) if _pos_num(p.get("price")) else None
    return {"sku_id":sku_id,"our_price":our,"records":recs,"analysis":analyze_prices(sku_id,our) if our else None,"price_history":price_history.get(sku_id,[])}

@app.get("/alerts", tags=["Alerts"])
def list_alerts(severity: Optional[str]=None, sku_id: Optional[str]=None):
    res=list(reversed(alerts))
    if severity: res=[a for a in res if a["severity"]==severity.upper()]
    if sku_id: res=[a for a in res if a["sku_id"]==sku_id]
    return {"alerts":res,"total":len(res),"unread":sum(1 for a in res if not a["is_read"])}

@app.post("/alerts/{alert_id}/read", tags=["Alerts"])
def mark_read(alert_id: str):
    for a in alerts:
        if a["alert_id"]==alert_id: a["is_read"]=True; save_state(); return {"message":"Marked read"}
    raise HTTPException(404,"Alert not found")

@app.post("/alerts/mark-all-read", tags=["Alerts"])
def mark_all_read():
    for a in alerts: a["is_read"]=True
    save_state(); return {"message":f"All {len(alerts)} alerts marked read"}

@app.post("/alerts/rules", tags=["Alerts"])
def alert_rules(rule: Dict[str,Any]):
    return {"message":"Rule noted","rule":rule}

@app.post("/seed-demo-data", tags=["Demo"])
def seed_demo():
    demo_products = [
        {"sku_id":"SHOE001","product_title":"Nike Blue Running Shoes","brand":"Nike","category":"Shoes","price":"3999","mrp":"4999","availability":"in_stock","color":"Blue","material":"Mesh","size":"UK 9","description":"Lightweight running shoes with breathable mesh upper and cushioned sole for maximum performance.","image_url":"https://example.com/nike-shoes.jpg","source":"demo"},
        {"sku_id":"DRESS001","product_title":"Red Dress","brand":"Zara","category":"Dresses","price":"1799","mrp":"2499","availability":"in_stock","color":"Red","description":"Stylish red dress.","image_url":"https://example.com/red-dress.jpg","source":"demo"},
        {"sku_id":"BAG001","product_title":"","brand":"Puma","category":"Bags","price":"abc","mrp":"1299","availability":"out_of_stock","source":"demo"},
        {"sku_id":"SHIRT001","product_title":"Allen Solly","brand":"Allen Solly","category":"Shirts","price":"1299","mrp":"999","availability":"in_stock","source":"demo"},
        {"sku_id":"WATCH001","product_title":"Fastrack Casual Watch Black Dial Men","brand":"Fastrack","category":"Watches","price":"1899","mrp":"2499","availability":"in_stock","color":"Black","material":"Stainless Steel","description":"Stylish casual watch with black dial, stainless steel case and leather strap. Water resistant.","image_url":"https://example.com/fastrack-watch.jpg","source":"demo"},
    ]
    demo_competitors = {
        "SHOE001":[{"sku_id":"SHOE001","platform":"Amazon","competitor_price":3499,"currency":"INR","competitor_url":"https://amazon.in/shoe001","last_checked_at":now_iso()},{"sku_id":"SHOE001","platform":"Myntra","competitor_price":3799,"currency":"INR","competitor_url":"https://myntra.com/shoe001","last_checked_at":now_iso()},{"sku_id":"SHOE001","platform":"Ajio","competitor_price":3599,"currency":"INR","competitor_url":"https://ajio.com/shoe001","last_checked_at":now_iso()}],
        "DRESS001":[{"sku_id":"DRESS001","platform":"Ajio","competitor_price":1599,"currency":"INR","competitor_url":"https://ajio.com/dress001","last_checked_at":now_iso()},{"sku_id":"DRESS001","platform":"Meesho","competitor_price":1399,"currency":"INR","competitor_url":"https://meesho.com/dress001","last_checked_at":now_iso()}],
        "BAG001":[{"sku_id":"BAG001","platform":"Amazon","competitor_price":999,"currency":"INR","competitor_url":"https://amazon.in/bag001","last_checked_at":now_iso()},{"sku_id":"BAG001","platform":"TataCliq","competitor_price":1100,"currency":"INR","competitor_url":"https://tatacliq.com/bag001","last_checked_at":now_iso()}],
        "WATCH001":[{"sku_id":"WATCH001","platform":"Amazon","competitor_price":1750,"currency":"INR","competitor_url":"https://amazon.in/watch001","last_checked_at":now_iso()},{"sku_id":"WATCH001","platform":"Myntra","competitor_price":1850,"currency":"INR","competitor_url":"https://myntra.com/watch001","last_checked_at":now_iso()}],
    }
    for p in demo_products:
        p["issues"]=validate_product(p); p["quality_score"]=quality_score(p["issues"]); p["title_enhancement"]=enhance_title(p)
        products[p["sku_id"]]=p
        for issue in p["issues"]: push_alert(p["sku_id"],issue["severity"],"LISTING_ISSUE",f"SKU {p['sku_id']}: {issue['message']}")
    for sku,recs in demo_competitors.items():
        competitor_prices[sku]=recs
        prod=products.get(sku,{})
        if _pos_num(prod.get("price")): price_alerts(sku,float(prod["price"]))
    save_state()
    return {"message":"Demo data loaded","products_loaded":len(demo_products)}
