"""ຕົ້ນທຶນແບບເຂົ້າກ່ອນ ອອກກ່ອນ (FIFO).

ສິນຄ້າແຕ່ລະງວດທີ່ຮັບເຂົ້າເກັບເປັນ StockLot ພ້ອມຕົ້ນທຶນຂອງງວດນັ້ນ. ຕອນຂາຍຕັດງວດເກົ່າສຸດກ່ອນ
ແລ້ວບັນທຶກຕົ້ນທຶນແທ້ໄວ້ໃນ SaleItem.cost_total, ກຳໄລຂອງບິນຈຶ່ງບໍ່ປ່ຽນຕາມຕົ້ນທຶນໃໝ່.
"""
import json
from models import db, StockLot

EPS = 1e-6


def _stock_of(product):
    """ສິນຄ້າທີ່ຖືສະຕັອກແທ້ ແລະ ຈຳນວນສະຕັອກຕໍ່ການຂາຍ 1 ໜ່ວຍ"""
    if product.base_id:
        return product.base, product.pack_qty * _per_unit(product.base)
    return product, _per_unit(product)


def _per_unit(product):
    """ຂາຍ 1 ໂຕນ ຕັດ stock 20, ໜ່ວຍອື່ນຕັດ 1"""
    return 20 if product.unit == "ໂຕນ" else 1


def _lots(product):
    return StockLot.query.filter(StockLot.product_id == product.id, StockLot.qty_left > 0)\
        .order_by(StockLot.id).all()


def _take(product, qty):
    """ຕັດຈາກງວດເກົ່າສຸດກ່ອນ → [[lot_id, ຈຳນວນ, ຕົ້ນທຶນ], ...]"""
    used = []
    for lot in _lots(product):
        if qty <= EPS:
            break
        n = min(lot.qty_left, qty)
        lot.qty_left -= n
        qty -= n
        used.append([lot.id, n, lot.cost_price])
    if qty > EPS:  # ຂາຍເກີນຈຳນວນທີ່ມີໃນລະບົບ: ໃຊ້ຕົ້ນທຶນປັດຈຸບັນ
        used.append([None, qty, product.cost_price or 0])
    return used


def sync_lots(product):
    """ໃຫ້ຍອດລວມຂອງທຸກງວດເທົ່າ stock (stock ເກົ່າ, ນຳເຂົ້າ Excel ຫຼື ແກ້ຈຳນວນເອງ)"""
    db.session.flush()
    diff = max(0, product.stock_qty or 0) - sum(l.qty_left for l in _lots(product))
    if diff > EPS:
        db.session.add(StockLot(product_id=product.id, qty_left=diff, cost_price=product.cost_price or 0))
    elif diff < -EPS:
        _take(product, -diff)


def receive(product, qty, cost):
    if product.base_id:  # ຮັບເຂົ້າເປັນໂຕນ → ບວກໃສ່ສິນຄ້າຫຼັກເປັນສອບ
        product, qty, cost = product.base, qty * product.pack_qty, cost / product.pack_qty
    sync_lots(product)
    product.stock_qty += qty
    if cost > 0:
        product.cost_price = cost
    sync_lots(product)


def sell(item, product):
    """ຕັດ stock ແລະ ບັນທຶກຕົ້ນທຶນໃສ່ລາຍການຂາຍ"""
    product, per = _stock_of(product)
    sync_lots(product)
    n = item.qty * per
    used = _take(product, n)
    product.stock_qty = max(0, product.stock_qty - n)
    item.cost_total = sum(q * c for _, q, c in used) / _per_unit(product)
    item.cost_lots = json.dumps(used)


def unsell(item, qty=None):
    """ສິນຄ້າກັບຄືນງວດເດີມ: ທັງລາຍການ (ຍົກເລີກບິນ) ຫຼື ສະເພາະ qty (ຮັບຄືນ).
    ຮັບຄືນບາງສ່ວນ ຄືນງວດທີ່ຕັດຫຼ້າສຸດກ່ອນ ແລະ ຫຼຸດຕົ້ນທຶນຂອງລາຍການຕາມ"""
    qty = item.qty if qty is None else qty
    product, per = _stock_of(item.product)
    sync_lots(product)
    used = json.loads(item.cost_lots or "[]")
    back = sum(n for _, n, _ in used) * qty / item.qty
    kept = []
    for lot_id, n, cost in reversed(used):
        give = min(n, back)
        back -= give
        lot = lot_id and db.session.get(StockLot, lot_id)
        if lot and lot.product_id == product.id:  # ຂາຍກ່ອນຜູກສະຕັອກ: ໃຊ້ຕົ້ນທຶນປັດຈຸບັນ
            lot.qty_left += give
        if n - give > EPS:
            kept.insert(0, [lot_id, n - give, cost])
    product.stock_qty += qty * per
    sync_lots(product)
    if qty < item.qty:
        before = sum(n * c for _, n, c in used)
        left = sum(n * c for _, n, c in kept) / before if before else 1 - qty / item.qty
        item.cost_total = (item.cost_total or 0) * left
        item.cost_lots = json.dumps(kept) if used else item.cost_lots


def change_cost(product, old_cost):
    """ແກ້ຕົ້ນທຶນໂດຍບໍ່ໄດ້ເພີ່ມ stock = ແກ້ໂຕເລກທີ່ໃສ່ຜິດ, ງວດທີ່ໃຊ້ຕົ້ນທຶນເກົ່ານັ້ນປ່ຽນຕາມ"""
    for lot in _lots(product):
        if lot.cost_price == old_cost:
            lot.cost_price = product.cost_price


def link(product, base_id, pack_qty):
    """ໃຊ້ສະຕັອກຮ່ວມກັບສິນຄ້າຫຼັກ (base_id=None ເພື່ອຍົກເລີກ). ສະຕັອກຂອງຕົນເອງທີ່ມີຢູ່ກ່ອນບໍ່ນັບອີກ"""
    if base_id and not product.base_id and product.id:
        for lot in _lots(product):
            lot.qty_left = 0
    product.base_id, product.pack_qty = base_id, pack_qty
    db.session.flush()
