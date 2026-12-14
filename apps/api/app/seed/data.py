"""Idempotent, fictional and de-identified Chinese ecommerce demo data."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy.orm import Session
from ..models import AuditLog, Case, Evidence, InventorySnapshot, Order, OrderItem, PolicyDecisionRecord, ReturnExchangeRequest, ReturnPolicy
from ..services.eligibility import persist_decision

DEMO_ORIGIN = "deidentified_demo"
def dt(v):
    x=datetime.fromisoformat(v.replace("Z","+00:00")); return x if x.tzinfo else x.replace(tzinfo=timezone.utc)
def ev(i,t,s,title,summary,when,reliability,fields,**extra):
    address, latitude, longitude = extra.pop("address", None), extra.pop("latitude", None), extra.pop("longitude", None)
    return {"id":i,"type":t,"source":s,"title":title,"summary":summary,"when":when,"reliability":reliability,"address":address,"latitude":latitude,"longitude":longitude,"content":{"demo_data":True,"deidentified":True,"structured_content":fields,**extra}}

def nr_cases():
    return [
      {"id":"SBX-NRD-001","title":"未收到货｜无线降噪耳机","status":"evidence_ready","claim":"买家李**反馈订单显示已签收，但本人及家人均未收到包裹，申请核查投递情况。","order":["PL202612010001","无线降噪耳机 · SKU WH-1001","上海市浦东新区（详细地址已脱敏）","fulfilled","599.00"],"e":[
        ev("EV-001-01","order_record","订单系统导入","订单与履约记录","订单已支付，仓库已出库。","2026-12-01T09:12:00+08:00","high",{"订单号":"PL202612010001","买家":"李**","手机号":"138****4821","收货地区":"上海市浦东新区（详细地址已脱敏）","商品":"无线降噪耳机","SKU":"WH-1001","规格":"曜石黑","数量":1,"单价":"¥599.00","订单金额":"¥599.00","支付状态":"已支付","履约状态":"已出库","下单时间":"2026-12-01 09:12"}),
        ev("EV-001-02","shipment_event","物流数据导入","物流轨迹记录","包裹已由承运商揽收并派送。","2026-12-02T09:30:00+08:00","high",{"承运商":"顺丰速运（示例）","运单号":"SFDEMO20261201001","事件节点":"到达浦东派送网点","发生时间":"2026-12-02 09:30","地点":"上海市浦东新区","配送说明":"等待派送"},status="accepted"),
        ev("EV-001-03","shipment_event","物流数据导入","物流轨迹记录","承运商记录显示已送达。","2026-12-02T14:18:00+08:00","high",{"承运商":"顺丰速运（示例）","运单号":"SFDEMO20261201001","事件节点":"已签收","发生时间":"2026-12-02 14:18","地点":"上海市浦东新区","配送说明":"前台代收"},status="delivered"),
        ev("EV-001-04","delivery_proof","物流数据导入","签收或投递证明","存在代收说明及脱敏位置记录，需人工核对。","2026-12-02T14:17:00+08:00","medium",{"证明编号":"POD-DEMO-202612-001","投递时间":"2026-12-02 14:17","投递地点":"上海市浦东新区（详细地址已脱敏）","关联运单":"SFDEMO20261201001","签收方式":"前台代收","证明摘要":"已记录代收说明；图片与定位仅供人工复核。"},expected_gps={"lat":31.2304,"lng":121.4737},signature="前台代收"),
        ev("EV-001-05","customer_message","客服沟通记录","用户沟通记录","买家在签收后两日内反馈未收到货。","2026-12-04T10:06:00+08:00","medium",{"沟通渠道":"在线客服","发送时间":"2026-12-04 10:06","方向":"买家 → 客服","用户说明":"订单显示前台代收，但物业和家人均未收到，请协助核查。","关联订单":"PL202612010001"})]},
      {"id":"SBX-NRD-002","title":"未收到货｜智能防丢器（投递信息冲突）","status":"human_review_required","claim":"买家王**反馈未收到智能防丢器；物流投递地点与订单收货区域存在冲突。","order":["PL202612020014","智能防丢器 · SKU TAG-MINI-02","北京市朝阳区（详细地址已脱敏）","fulfilled","79.00"],"e":[
        ev("EV-002-01","order_record","订单系统导入","订单与履约记录","订单已支付并完成出库。","2026-12-02T10:10:00+08:00","high",{"订单号":"PL202612020014","买家":"王**","手机号":"139****7316","收货地区":"北京市朝阳区（详细地址已脱敏）","商品":"智能防丢器","SKU":"TAG-MINI-02","规格":"白色","数量":1,"单价":"¥79.00","订单金额":"¥79.00","支付状态":"已支付","履约状态":"已出库","下单时间":"2026-12-02 10:10"}),
        ev("EV-002-02","customer_statement","客服沟通记录","用户沟通记录","买家明确否认收货。","2026-12-04T09:00:00+08:00","medium",{"沟通渠道":"在线客服","发送时间":"2026-12-04 09:00","方向":"买家 → 客服","用户说明":"从未收到该包裹，楼下前台也没有代收记录。","关联订单":"PL202612020014"}),
        ev("EV-002-03","carrier_status","物流数据导入","物流轨迹记录","物流状态显示投递完成。","2026-12-04T15:45:00+08:00","medium",{"承运商":"中通快递（示例）","运单号":"ZTDEMO20261202014","事件节点":"已签收","发生时间":"2026-12-04 15:45","地点":"北京市海淀区","配送说明":"本人签收"},status="delivered"),
        ev("EV-002-04","proof_of_delivery","物流数据导入","签收或投递证明","投递照片位置与订单收货地区不一致，签收信息不可辨认。","2026-12-04T15:44:00+08:00","low",{"证明编号":"POD-DEMO-202612-014","投递时间":"2026-12-04 15:44","投递地点":"北京市海淀区（与订单收货区不一致）","关联运单":"ZTDEMO20261202014","签收方式":"签名不可辨认","证明摘要":"投递地点与订单地址区域不一致，需人工升级处理。"},address="北京市海淀区（详细地址已脱敏）",latitude=39.9000,longitude=116.3000,expected_gps={"lat":39.9042,"lng":116.4074},signature="不可辨认",condition_conflict=True),
        ev("EV-002-05","shipment_event","物流数据导入","物流轨迹记录","承运商路由记录包含地址校验异常。","2026-12-04T14:30:00+08:00","medium",{"承运商":"中通快递（示例）","运单号":"ZTDEMO20261202014","事件节点":"地址校验异常","发生时间":"2026-12-04 14:30","地点":"北京市海淀区","配送说明":"地址信息待核验"})]},
      {"id":"SBX-NRD-003","title":"未收到货｜可折叠收纳箱（物流证据不足）","status":"needs_more_evidence","claim":"买家陈**反馈预计送达日后仍未收到包裹，当前缺少末端投递记录。","order":["PL202612010032","可折叠收纳箱 · SKU BOX-FOLD-45","广州市天河区（详细地址已脱敏）","in_transit","69.00"],"e":[
        ev("EV-003-01","order_record","订单系统导入","订单与履约记录","订单已支付并已出库。","2026-12-01T11:00:00+08:00","high",{"订单号":"PL202612010032","买家":"陈**","手机号":"137****9042","收货地区":"广州市天河区（详细地址已脱敏）","商品":"可折叠收纳箱","SKU":"BOX-FOLD-45","规格":"45L 灰色","数量":1,"单价":"¥69.00","订单金额":"¥69.00","支付状态":"已支付","履约状态":"运输中","下单时间":"2026-12-01 11:00"}),
        ev("EV-003-02","shipment_event","物流数据导入","物流轨迹记录","仅有电子面单创建记录。","2026-12-01T12:00:00+08:00","medium",{"承运商":"圆通速递（示例）","运单号":"YTDEMO20261201032","事件节点":"电子面单已生成","发生时间":"2026-12-01 12:00","地点":"广州市","配送说明":"暂无揽收后节点"},status="label_created"),
        ev("EV-003-03","shipment_event","物流数据导入","物流轨迹记录","仅确认承运商已揽收，未提供末端派送或签收信息。","2026-12-02T08:15:00+08:00","medium",{"承运商":"圆通速递（示例）","运单号":"YTDEMO20261201032","事件节点":"快件已揽收","发生时间":"2026-12-02 08:15","地点":"广州市白云区","配送说明":"缺少末端派送及签收记录"},status="accepted"),
        ev("EV-003-04","customer_message","客服沟通记录","用户沟通记录","买家已提交未收到货说明。","2026-12-08T10:30:00+08:00","medium",{"沟通渠道":"在线客服","发送时间":"2026-12-08 10:30","方向":"买家 → 客服","用户说明":"预计送达时间已过，物流一直没有更新，请核实。","关联订单":"PL202612010032"})]}]

def upsert_nr(db,d):
    c=db.get(Case,d["id"]) or Case(id=d["id"],title=d["title"],claimant_statement=d["claim"]); db.add(c)
    c.title,c.status,c.dispute_type,c.claimant_statement,c.data_origin=d["title"],d["status"],"item_not_received",d["claim"],DEMO_ORIGIN
    ref,item,address,status,amount=d["order"]
    if not c.order: c.order=Order(sandbox_order_ref=ref,item_description=item,amount=Decimal(amount),currency="CNY",shipping_address=address,fulfillment_status=status)
    else: c.order.sandbox_order_ref,c.order.item_description,c.order.amount,c.order.currency,c.order.shipping_address,c.order.fulfillment_status=ref,item,Decimal(amount),"CNY",address,status
    for x in d["e"]:
        row=db.get(Evidence,x["id"])
        if not row: row=Evidence(id=x["id"],case_id=c.id,type=x["type"],source=x["source"],title=x["title"],summary=x["summary"],occurred_at=dt(x["when"]),address=x["address"],latitude=x["latitude"],longitude=x["longitude"],reliability=x["reliability"],content_json=x["content"]); db.add(row)
        else: row.case_id,row.type,row.source,row.title,row.summary,row.occurred_at,row.address,row.latitude,row.longitude,row.reliability,row.content_json=c.id,x["type"],x["source"],x["title"],x["summary"],dt(x["when"]),x["address"],x["latitude"],x["longitude"],x["reliability"],x["content"]
    return c

def returns_and_exchange(db):
    now=datetime.now(timezone.utc).replace(microsecond=0); results=[]
    defs=[("DEMO-RET-001","退货申请｜无线降噪耳机","return","李**","138****4821","PL202612080081","WH-1001","无线降噪耳机",{"颜色":"曜石黑"},"599.00","上海市浦东新区（详细地址已脱敏）","7天无理由退货",None), ("DEMO-EXC-001","换货申请｜保暖羽绒服","exchange","王**","139****7316","PL202612070126","JKT-DOWN-88","轻量保暖羽绒服",{"颜色":"米白","尺码":"M"},"429.00","杭州市西湖区（详细地址已脱敏）","尺码不合适",{"sku":"JKT-DOWN-88-L-WHT","颜色":"米白","尺码":"L"})]
    for cid,title,typ,buyer,phone,order_no,sku,product,variant,price,region,reason,target in defs:
        c=db.get(Case,cid)
        if not c: c=Case(id=cid,title=title,status="evidence_ready",dispute_type=f"{typ}_request",claimant_statement=f"买家{buyer}申请{'退货' if typ=='return' else '换货'}：{reason}。",data_origin=DEMO_ORIGIN); c.order=Order(sandbox_order_ref=order_no,item_description=f"{product} · {sku}",amount=Decimal(price),currency="CNY",shipping_address=region,fulfillment_status="fulfilled"); db.add(c); db.flush()
        oi=db.query(OrderItem).filter_by(order_id=c.order.id,sku=sku).first()
        if not oi: oi=OrderItem(id=f"OI-{cid}",order_id=c.order.id,sku=sku,product_name=product,quantity=1,unit_price=Decimal(price),purchased_at=now-timedelta(days=8),final_sale=False,returnable=True,variant_attributes_json=variant); db.add(oi)
        order_fields={"订单号":order_no,"买家":buyer,"手机号":phone,"邮箱":"li***@example.com","收货地区":region,"商品":product,"SKU":sku,"规格":variant,"数量":1,"单价":f"¥{price}","订单金额":f"¥{price}","支付状态":"已支付","履约状态":"已签收","下单时间":(now-timedelta(days=8)).isoformat()}
        cond="外包装拆封，商品主体无划痕，配件/吊牌齐全"
        rows=[ev(f"{cid}-EV-001","order_record","订单系统导入","订单与履约记录","订单已支付、已签收，商品归属可追溯。",(now-timedelta(days=8)).isoformat(),"high",order_fields),ev(f"{cid}-EV-002","refund_record","售后申请记录","退款/售后申请记录",f"买家在政策期限内提交{'退货' if typ=='return' else '换货'}申请。",(now-timedelta(days=1)).isoformat(),"high",{"售后单号":f"AFTER-{order_no[-6:]}","申请类型":"退货" if typ=="return" else "换货","申请原因":reason,"申请时间":(now-timedelta(days=1)).isoformat(),"金额":f"¥{price}","商品状态":cond,"用户说明":"该说明仅作为申请信息，不单独确认商品状态。","当前状态":"待审核"}),ev(f"{cid}-EV-003","inspection","商品验货记录","商品验货记录","验货记录可追溯地支持商品状态判断。",now.isoformat(),"high",{"检查时间":now.isoformat(),"检查结果":"符合退换条件","缺陷说明":"未发现影响二次销售的污渍、划痕或缺件","检查人":"售后质检员（示例）","关联商品":f"{product} · {sku}","商品状态说明":cond,"审核备注":"已脱敏示例材料。"})]
        if typ=="return": rows.append(ev(f"{cid}-EV-004","shipment_event","物流数据导入","退货物流/签收记录","退回商品物流已揽收，待仓库签收。",now.isoformat(),"medium",{"承运商":"顺丰速运（示例）","运单号":"SFRETURNDEMO0081","事件节点":"已揽收","发生时间":now.isoformat(),"地点":"上海市浦东新区","配送说明":"退回仓库途中"}))
        else: rows.append(ev(f"{cid}-EV-004","inventory_snapshot","库存系统快照","库存快照","目标规格库存快照为只读核验材料，不会锁定库存。",now.isoformat(),"high",{"SKU":target["sku"],"目标规格":{"颜色":target["颜色"],"尺码":target["尺码"]},"可用库存":12,"预留库存":3,"快照时间":now.isoformat(),"数据新鲜度":"在政策允许时效内","说明":"仅用于资格判断；不执行库存预留或修改。"}))
        for x in rows:
            if not db.get(Evidence,x["id"]): db.add(Evidence(id=x["id"],case_id=cid,type=x["type"],source=x["source"],title=x["title"],summary=x["summary"],occurred_at=dt(x["when"]),reliability=x["reliability"],content_json=x["content"]))
        db.flush(); r=db.query(ReturnExchangeRequest).filter_by(case_id=cid).first()
        if not r: r=ReturnExchangeRequest(id=f"RER-{cid}",case_id=cid,order_item_id=oi.id,request_type=typ,reason_code="size_issue" if typ=="exchange" else "changed_mind",requested_at=now-timedelta(days=1),requested_quantity=1,requested_variant_json=target,item_condition_statement=cond,condition_evidence_ids_json=[f"{cid}-EV-003"],status="under_review",data_origin=DEMO_ORIGIN); db.add(r)
        if typ=="exchange" and not db.get(InventorySnapshot,f"INV-{cid}-FRESH"): db.add(InventorySnapshot(id=f"INV-{cid}-FRESH",sku=target["sku"],variant_attributes_json=target,available_quantity=12,reserved_quantity=3,snapshot_at=now,source_reference="库存系统快照（已脱敏示例）",data_origin=DEMO_ORIGIN))
        db.flush()
        if not db.query(PolicyDecisionRecord).filter_by(request_id=r.id).first(): persist_decision(db,r,evaluation_at=now)
        results.append(c)
    return results

def seed_database(db: Session):
    if not db.query(ReturnPolicy).filter_by(policy_code="SBX-RET-30D",version=1).first(): db.add(ReturnPolicy(id="POL-SBX-RET-30D-V1",policy_code="SBX-RET-30D",version=1,effective_from=dt("2025-01-01T00:00:00Z"),return_window_days=30,final_sale_rule="ineligible",condition_evidence_required=True,exchange_inventory_required=True,inventory_freshness_minutes=60,clauses_json={"RET-30D-01":"申请须在购买后 30 天内提出。","RET-FINAL-SALE-02":"特价/Final Sale 商品不支持退换。","RET-CONDITION-03":"须提供可追溯的商品状态材料。","EXCHANGE-INVENTORY-02":"换货目标规格须有新鲜库存快照支持。"},active=True))
    seeded=[upsert_nr(db,x) for x in nr_cases()]; db.flush(); seeded+=returns_and_exchange(db)
    for c in seeded:
        if not db.query(AuditLog).filter_by(case_id=c.id,action="case_seeded").first(): db.add(AuditLog(case_id=c.id,actor_type="system",actor_id="demo-data-seed",action="case_seeded",payload_json={"dataset":"deidentified-ecommerce-demo-v2","data_origin":DEMO_ORIGIN}))
    db.commit()
