"""ຕົ້ນທຶນແບບເຂົ້າກ່ອນ ອອກກ່ອນ (FIFO).

ສິນຄ້າແຕ່ລະງວດທີ່ຮັບເຂົ້າເກັບເປັນ StockLot ພ້ອມຕົ້ນທຶນຂອງງວດນັ້ນ. ຕອນຂາຍຕັດງວດເກົ່າສຸດກ່ອນ
ແລ້ວບັນທຶກຕົ້ນທຶນແທ້ໄວ້ໃນ SaleItem.cost_total, ກຳໄລຂອງບິນຈຶ່ງບໍ່ປ່ຽນຕາມຕົ້ນທຶນໃໝ່.
"""
import json
from models import db, StockLot

EPS = 1e-6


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
    sync_lots(product)
    product.stock_qty += qty
    if cost > 0:
        product.cost_price = cost
    sync_lots(product)


def sell(item, product):
    """ຕັດ stock ແລະ ບັນທຶກຕົ້ນທຶນໃສ່ລາຍການຂາຍ"""
    sync_lots(product)
    n = item.qty * _per_unit(product)
    used = _take(product, n)
    product.stock_qty = max(0, product.stock_qty - n)
    item.cost_total = sum(q * c for _, q, c in used) / _per_unit(product)
    item.cost_lots = json.dumps(used)


def unsell(item):
    """ຍົກເລີກບິນ: ສິນຄ້າກັບຄືນງວດເດີມ"""
    product = item.product
    sync_lots(product)
    for lot_id, n, _ in json.loads(item.cost_lots or "[]"):
        if lot_id:
            db.session.get(StockLot, lot_id).qty_left += n
    product.stock_qty += item.qty * _per_unit(product)
    sync_lots(product)


def change_cost(product, old_cost):
    """ແກ້ຕົ້ນທຶນໂດຍບໍ່ໄດ້ເພີ່ມ stock = ແກ້ໂຕເລກທີ່ໃສ່ຜິດ, ງວດທີ່ໃຊ້ຕົ້ນທຶນເກົ່ານັ້ນປ່ຽນຕາມ"""
    for lot in _lots(product):
        if lot.cost_price == old_cost:
            lot.cost_price = product.cost_price
