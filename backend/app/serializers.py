import json

from sqlalchemy import select

from .models import (
    Dish,
    DisposalTask,
    DiningSession,
    OrderLine,
    OrderRound,
    Staff,
    WorkItem,
)
from .services.domain import ACTIVE_ITEM_STATES, available


def staff_out(s: Staff) -> dict:
    return {
        "id": s.id,
        "username": s.username,
        "name": s.name,
        "role": s.role,
        "station": s.station,
    }


def dish_out(d: Dish) -> dict:
    return {
        "code": d.code,
        "name": d.name,
        "station": d.station,
        "cook_seconds": d.cook_seconds,
        "max_wait_seconds": d.max_wait_seconds,
        "daily_total": d.daily_total,
        "reserved": d.reserved,
        "consumed": d.consumed,
        "available": available(d),
        "price": d.price,
        "spec_options": json.loads(d.spec_options),
    }


def item_out(db, i: WorkItem) -> dict:
    line = db.get(OrderLine, i.line_id)
    dish = db.get(Dish, line.dish_code)
    started_by = db.get(Staff, i.started_by) if i.started_by else None
    handed_by = db.get(Staff, i.handed_by) if i.handed_by else None
    served_by = db.get(Staff, i.served_by) if i.served_by else None
    return {
        "id": i.id,
        "code": i.code,
        "line_no": line.line_no,
        "line_id": i.line_id,
        "seq": i.seq,
        "station": i.station,
        "dish_code": line.dish_code,
        "dish_name": line.dish_name_snapshot,
        "spec_text": line.spec_text,
        "cook_seconds": dish.cook_seconds,
        "max_wait_seconds": dish.max_wait_seconds,
        "status": i.status,
        "held": i.held,
        "started_at": i.started_at,
        "cook_due_at": i.cook_due_at,
        "ready_at": i.ready_at,
        "ready_deadline": i.ready_deadline,
        "handed_at": i.handed_at,
        "served_at": i.served_at,
        "started_by": started_by.name if started_by else None,
        "handed_by": handed_by.name if handed_by else None,
        "served_by": served_by.name if served_by else None,
    }


def line_out(db, line: OrderLine) -> dict:
    items = db.scalars(
        select(WorkItem).where(WorkItem.line_id == line.id).order_by(WorkItem.seq)
    ).all()
    served = sum(1 for i in items if i.status == "served")
    in_progress = sum(1 for i in items if i.status in ACTIVE_ITEM_STATES)
    return {
        "id": line.id,
        "line_no": line.line_no,
        "round_id": line.round_id,
        "dish_code": line.dish_code,
        "dish_name": line.dish_name_snapshot,
        "spec": json.loads(line.spec_snapshot),
        "spec_text": line.spec_text,
        "unit_price": line.unit_price,
        "qty": line.qty,
        "original_qty": line.original_qty,
        "remark": line.remark,
        "status": line.status,
        "served_qty": served,
        "in_progress_qty": in_progress,
        "items": [item_out(db, i) for i in items],
    }


def round_out(db, rnd: OrderRound) -> dict:
    lines = db.scalars(
        select(OrderLine).where(OrderLine.round_id == rnd.id).order_by(OrderLine.line_no)
    ).all()
    return {
        "id": rnd.id,
        "round_no": rnd.round_no,
        "dispatch_policy": rnd.dispatch_policy,
        "status": rnd.status,
        "created_at": rnd.created_at,
        "ended_at": rnd.ended_at,
        "lines": [line_out(db, l) for l in lines],
    }


def session_out(db, s: DiningSession, now: int) -> dict:
    rounds = db.scalars(
        select(OrderRound)
        .where(OrderRound.session_id == s.id)
        .order_by(OrderRound.round_no)
    ).all()
    items = db.scalars(
        select(WorkItem).where(WorkItem.session_id == s.id)
    ).all()
    # 顾客尚未收到：仍在流程中的份 + 转处置（永远收不到）的份
    not_received = [
        item_out(db, i)
        for i in items
        if i.status in ACTIVE_ITEM_STATES or i.status == "disposal"
    ]
    return {
        "id": s.id,
        "code": s.code,
        "physical_table_no": s.physical_table_no,
        "status": s.status,
        "created_at": s.created_at,
        "ended_at": s.ended_at,
        "sim_now": now,
        "rounds": [round_out(db, r) for r in rounds],
        "not_received_count": len(not_received),
        "not_received": not_received,
    }


def disposal_out(db, t: DisposalTask) -> dict:
    item = db.get(WorkItem, t.work_item_id)
    line = db.get(OrderLine, item.line_id)
    confirmer = db.get(Staff, t.confirmed_by) if t.confirmed_by else None
    return {
        "id": t.id,
        "work_item_code": item.code,
        "line_no": line.line_no,
        "session_code": db.get(DiningSession, t.session_id).code,
        "reason": t.reason,
        "status": t.status,
        "created_at": t.created_at,
        "confirmed_at": t.confirmed_at,
        "confirmed_by": confirmer.name if confirmer else None,
        "note": t.note,
    }
