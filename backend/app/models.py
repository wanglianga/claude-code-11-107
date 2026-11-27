from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from .config import settings


class Base(DeclarativeBase):
    pass


class SimClock(Base):
    __tablename__ = "sim_clock"
    id = Column(Integer, primary_key=True)
    now = Column(Integer, nullable=False, default=0)  # 模拟秒，自模拟纪元起


class Dish(Base):
    """虚构菜单。可售份数 = daily_total - reserved - consumed。"""

    __tablename__ = "menu_dishes"

    code = Column(String(16), primary_key=True)
    name = Column(String(64), nullable=False)
    station = Column(String(16), nullable=False)  # HOT/STM/CLD/STD
    cook_seconds = Column(Integer, nullable=False)
    max_wait_seconds = Column(Integer, nullable=False)  # 做好后允许等待，超出转处置
    daily_total = Column(Integer, nullable=False)
    reserved = Column(Integer, nullable=False, default=0)
    consumed = Column(Integer, nullable=False, default=0)
    price = Column(Integer, nullable=False)
    spec_options = Column(Text, nullable=False)  # JSON: {"辣度": [...], "份量": [...]}


class Staff(Base):
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True)
    username = Column(String(32), unique=True, nullable=False)
    password = Column(String(64), nullable=False)
    name = Column(String(32), nullable=False)
    role = Column(String(16), nullable=False)  # chef / runner / manager
    station = Column(String(16), nullable=True)  # 厨师所属工位


class DiningSession(Base):
    """桌次：标识一次实际用餐，不复用永久桌号。"""

    __tablename__ = "dining_sessions"

    id = Column(Integer, primary_key=True)
    code = Column(String(16), unique=True, nullable=False)  # 稳定桌次号，如 T-1001
    physical_table_no = Column(String(16), nullable=False)  # 物理桌号仅作记录
    status = Column(String(16), nullable=False, default="active")  # active/ended
    next_line_no = Column(Integer, nullable=False, default=1)
    created_at = Column(Integer, nullable=False)
    ended_at = Column(Integer, nullable=True)


class OrderRound(Base):
    """一轮：顾客一次确认生成一轮。"""

    __tablename__ = "order_rounds"
    __table_args__ = (UniqueConstraint("session_id", "round_no"),)

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("dining_sessions.id"), nullable=False)
    round_no = Column(Integer, nullable=False)
    dispatch_policy = Column(String(16), nullable=False, default="batch")  # batch/immediate
    status = Column(String(16), nullable=False, default="open")  # open/ended
    created_at = Column(Integer, nullable=False)
    ended_at = Column(Integer, nullable=True)


class OrderLine(Base):
    """点单行：稳定行号 + 菜品/规格快照。"""

    __tablename__ = "order_lines"
    __table_args__ = (UniqueConstraint("session_id", "line_no"),)

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("dining_sessions.id"), nullable=False)
    round_id = Column(Integer, ForeignKey("order_rounds.id"), nullable=False)
    line_no = Column(Integer, nullable=False)  # 桌次内稳定编号，撤单后不复用
    dish_code = Column(String(16), nullable=False)
    dish_name_snapshot = Column(String(64), nullable=False)
    spec_snapshot = Column(Text, nullable=False)  # JSON 快照
    spec_text = Column(String(128), nullable=False)
    unit_price = Column(Integer, nullable=False)
    qty = Column(Integer, nullable=False)  # 当前有效份数（改单减少后更新）
    original_qty = Column(Integer, nullable=False)
    remark = Column(String(256), nullable=False, default="")
    status = Column(String(24), nullable=False, default="draft")
    # draft / active / fully_served / cancelled
    created_at = Column(Integer, nullable=False)


class WorkItem(Base):
    """厨房工作项，一份一行；仅顾客确认后生成。"""

    __tablename__ = "work_items"

    id = Column(Integer, primary_key=True)
    code = Column(String(24), unique=True, nullable=False)  # 稳定编号 WI-{line_no}-{seq}
    line_id = Column(Integer, ForeignKey("order_lines.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("dining_sessions.id"), nullable=False)
    round_id = Column(Integer, ForeignKey("order_rounds.id"), nullable=False)
    station = Column(String(16), nullable=False)
    seq = Column(Integer, nullable=False)  # 该行内第几份
    # queued 待开做 / cooking 制作中 / ready 做好待传 / serving 传菜员已接手
    # / served 到桌 / cancelled 未开做退单释放 / disposal 转处置
    status = Column(String(16), nullable=False, default="queued")
    held = Column(Boolean, nullable=False, default=False)  # 齐套策略下暂存
    started_by = Column(Integer, ForeignKey("staff.id"), nullable=True)
    started_at = Column(Integer, nullable=True)
    cook_due_at = Column(Integer, nullable=True)  # 应做好时刻
    ready_at = Column(Integer, nullable=True)
    ready_deadline = Column(Integer, nullable=True)  # ready_at + max_wait
    handed_by = Column(Integer, ForeignKey("staff.id"), nullable=True)
    handed_at = Column(Integer, nullable=True)
    served_by = Column(Integer, ForeignKey("staff.id"), nullable=True)
    served_at = Column(Integer, nullable=True)


class DisposalTask(Base):
    """处置事项：开做后撤单 / 等待超限。耗用数不退回可售。"""

    __tablename__ = "disposal_tasks"

    id = Column(Integer, primary_key=True)
    work_item_id = Column(Integer, ForeignKey("work_items.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("dining_sessions.id"), nullable=False)
    reason = Column(String(32), nullable=False)  # line_cancelled / wait_exceeded
    status = Column(String(16), nullable=False, default="open")  # open/confirmed
    created_at = Column(Integer, nullable=False)
    confirmed_at = Column(Integer, nullable=True)
    confirmed_by = Column(Integer, ForeignKey("staff.id"), nullable=True)
    note = Column(String(256), nullable=False, default="")


class EventLog(Base):
    __tablename__ = "event_log"

    id = Column(Integer, primary_key=True)
    ts = Column(Integer, nullable=False)
    session_id = Column(Integer, nullable=True)
    kind = Column(String(48), nullable=False)
    actor = Column(String(64), nullable=False, default="system")
    payload = Column(Text, nullable=False, default="{}")


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (PrimaryKeyConstraint("key", "scope"),)

    key = Column(String(96), nullable=False)
    scope = Column(String(64), nullable=False)  # staff id 或 customer:session:x
    status_code = Column(Integer, nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(Integer, nullable=False)


def build_engine():
    return create_engine(
        settings.database_url,
        pool_size=10,
        max_overflow=20,
        connect_args={"options": "-c statement_timeout=5000"},
    )


engine = build_engine()
