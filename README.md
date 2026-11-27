# 堂食点单与出餐协作平台

围绕**同一次用餐（桌次）**协作的三屏系统：顾客确认页、厨房屏、传菜屏，外加一个可推进模拟时钟的厨房模拟器/管理台。
技术栈：**Vue 3 + Vite（前端） · FastAPI + SQLAlchemy 2（后端） · PostgreSQL 18（数据）**。所有菜单、员工、时间规则均为虚构资料。

---

## 1. 它解决了什么问题

服务员确认菜单只是开始，厨房“做完”不等于顾客“收到”。本系统把一次用餐拆成可核对的份级流程：

- **桌次 ≠ 永久桌号**：每次开桌生成独立桌次号 `T-1001…`，物理桌号仅作记录，不复用。
- **顾客确认才产生厨房工作项**：未确认的购物车对厨房不可见；确认后每个点单行按份生成稳定编号的工作项 `WI-S{桌次}L{行号}-{序号}`。
- **点单行稳定快照**：保留桌次内稳定行号（撤单后不复用）、菜名/规格 JSON 快照、份数、备注、单价快照。
- **份量两段式**：下单**预留** `reserved`，开做转**实际耗用** `consumed`；只有**未开做**的退单能把预留加回可售，已耗用永不回库。
- **三段确认**：做好（厨师）→ 待传 → 接手/到桌（传菜员），各自独立确认。
- **开做后撤行**：未开做的份释放预留；已开做的份生成**处置事项**，耗用数不加回可售。
- **工位与人**：厨师只能操作本工位工作项；换人、刷新、回执重传都不产生新工作项（状态去重 + 幂等键）。
- **传菜责任到份**：传菜员只确认自己实际接手、送达的份；一份到了不能关闭两份的工作；非接手人不能替确认。
- **出餐批次由实现者组织**：
  - `batch` 齐套：本轮全部做好才一次放行交接，少跑一轮但快菜多等；
  - `immediate` 分次：快菜做好立即放行，送得快但多跑一轮；
  - 成品超过菜单的“做好后允许等待秒数”，在时钟推进时**强制转处置**。
- **轮次结束条件**：该轮所有工作项已送达，或取消/处置事项全部确认完，本轮才结束；结账关桌另议，须所有轮次结束。

### 虚构菜单（时间单位＝模拟秒）

| 代码 | 菜名 | 工位 | 制作 | 做好后可等 | 日总量 |
| --- | --- | --- | --- | --- | --- |
| XH01 | 星焰小炒皇 | HOT 热菜 | 480（8 分钟） | 600 | 3 |
| JD02 | 翡翠水晶饺 | STM 蒸炖 | 120（2 分钟） | 600 | 5 |
| TL03 | 铁板黑椒牛柳 | HOT 热菜 | 420 | 480 | 2 |
| SH04 | 山泉老火汤 | STM 蒸炖 | 600 | 900 | 4 |
| BG05 | 冰霜鲜果杯 | CLD 冷菜 | 60 | 300 | 6 |
| DH06 | 招牌手作豆花 | CLD 冷菜 | 90 | 240 | 4 |

题面情形（同轮两道菜在独立工位各做 8 分钟、2 分钟，快菜可等 10 分钟，顾客 15 分钟＝900 秒前送齐）：
- 齐套路径：第 2 分钟快菜好→暂存，第 8 分钟慢菜好→一次交接两份，480 秒送齐；
- 分次路径：第 2 分钟先送快菜，第 8 分钟再送慢菜，同样 480 秒送齐。两条路径都有自动化测试。

---

## 2. 目录结构

```
107/
├── docker-compose.yml          # 一键启动 db + backend + frontend
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py             # FastAPI 路由
│   │   ├── models.py           # SQLAlchemy 模型（含行锁/联合唯一约束）
│   │   ├── services/domain.py  # 核心状态机、预留耗用、齐套、超时处置、幂等
│   │   ├── clock.py seed.py security.py serializers.py schemas.py ...
│   └── tests/
│       ├── conftest.py
│       ├── test_scenarios.py   # 13 个场景测试（五类冲突 + 两条出餐路径）
│       └── e2e_smoke.py        # 在线服务端到端冒烟
└── frontend/
    ├── Dockerfile nginx.conf
    └── src/views/              # 顾客/厨房/传菜/管理/登录 五个视图
```

---

## 3. 一键启动（Docker Compose）

```bash
cd /workspace/107
docker compose up --build
```

- 前端（顾客/厨房/传菜/管理四屏）：http://localhost:8080
- 后端 API：http://localhost:8000
- 后端启动时自动建表并写入虚构菜单与员工种子，无需手动迁移。

> 当前隔离容器未安装 Docker 守护进程，故 Compose 配置作为交付物提供；下方第 4 节给出在预装运行时上的等价本地启动方式，且已实际验证。

---

## 4. 本地开发启动（使用容器预装运行时，已验证）

### 4.1 准备数据库

```bash
PGPASSWORD=ccdev psql -h 127.0.0.1 -U ccdev -d postgres \
  -c "CREATE DATABASE dining_platform OWNER ccdev;"
```

### 4.2 后端

```bash
cd /workspace/107/backend
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
# 首次启动自动建表 + 种子；API 文档见 http://127.0.0.1:8000/docs
```

### 4.3 前端

```bash
cd /workspace/107/frontend
npm install --cache ./.npm-cache      # 若 ~/.npm 缓存有权限问题，指定项目内缓存
npm run dev                            # http://127.0.0.1:5173 ，/api 自动代理到 8000
```

---

## 5. 测试账号（密码统一 `123456`，虚构）

| 账号 | 姓名 | 角色 | 工位/权限 |
| --- | --- | --- | --- |
| `chef_hot` / `chef_hot2` | 贺灶 / 侯焱 | 厨师 | HOT 热菜（同工位两人，用于验证换人不重复开工） |
| `chef_stm` | 沈蒸 | 厨师 | STM 蒸炖 |
| `chef_cld` | 梁凉 | 厨师 | CLD 冷菜 |
| `runner_a` / `runner_b` | 阮传 / 饶达 | 传菜员 | 全工位接手/送达（两人用于争同一份） |
| `manager` | 管掌柜 | 值班经理 | 撤行、处置确认、关桌 |

顾客页无需登录；员工接口凭登录令牌访问，路由按角色拦截。

---

## 6. 手动验证方式（建议路径）

1. 顾客页开桌次（如物理桌 `A1`）→ 加菜选规格/备注 → 选“齐套”或“分次”→ **确认下单**，观察菜单可售份数立即减少（预留）。
2. 分别用 `chef_hot`、`chef_stm` 登录厨房屏，对本工位工作项点**开做**（预留转耗用）；用 `chef_cld` 尝试操作热菜项，应被 403 拒绝。
3. 管理台点“+2 分钟”推进时钟：快菜自动做好；齐套策略下显示“齐套暂存”，传菜屏看不到；分次策略下传菜屏立即可接手。
4. 再推进到第 8 分钟：齐套策略两份同时放行。传菜员登录传菜屏，逐份**接手**→**确认到桌**。
5. 用两个浏览器分别登录 `runner_a`/`runner_b` 抢同一份：只有一人接手成功；非接手人确认到桌返回 403。
6. 让一份成品停留超过其“做好后可等秒数”（如豆花 240 秒）再推进时钟：自动出现 `wait_exceeded` 处置事项，经理确认后轮次方可结束。
7. 全部轮次结束后，经理在管理台**关桌结账**；对已关桌桌次重传接手/送达回执，应被拒绝或幂等忽略。

### 自动化验证（已实际执行）

```bash
cd /workspace/107/backend
# 场景测试：自动创建并使用独立库 dining_test
.venv/bin/python -m pytest tests/test_scenarios.py -v
# 在线端到端冒烟：先起一个指向独立库 dining_e2e 的实例（端口 8001），再运行
DATABASE_URL=postgresql+psycopg://ccdev:ccdev@127.0.0.1:5432/dining_e2e \
  .venv/bin/uvicorn app.main:app --port 8001 &
BASE=http://127.0.0.1:8001 .venv/bin/python tests/e2e_smoke.py
```

本工作区实际执行结论：

- `pytest tests/test_scenarios.py` → **14 passed**；
- `tests/e2e_smoke.py` 对独立实例 → **ALL PASS（11 项断言）**；
- 前端 `npm run build` → 构建成功，Vite 对全部 5 个视图模块转译返回 200。

### 五类必现冲突与对应测试

| 冲突 | 测试 | 核对点 |
| --- | --- | --- |
| 两人争最后一份 | `test_two_sessions_compete_for_last_two_portions`（真实双线程）、`test_two_runners_compete_for_same_portion` | 行锁下恰好一桌抢齐 2 份、另一桌 409；一份只被一个传菜员接手 |
| 改单撞上开做 | `test_reduce_line_collides_with_started_portion`、`test_withdraw_after_started_creates_disposal_no_restock` | 减份整体拒绝且数据不变；撤行则已开做份转处置、耗用不回库 |
| 两份只到一份 | `test_runner_cannot_close_two_with_one_portion` | 整笔 409 无副作用、非接手人 403、逐份确认、未收份数准确 |
| 旧桌次晚到 | `test_late_receipt_for_closed_session_rejected` | 关桌后接手 409、送达幂等忽略、构造幽灵项仍被旧桌次守卫拦截 |
| 等待超限 | `test_wait_exceeded_forces_disposal_without_restock` | 超时强制转处置、耗用不变、确认处置后轮次才结束、顾客未收 +1 |

另有 `test_batch_policy_waits_and_releases_together` / `test_immediate_policy_delivers_fast_dish_at_minute_2`
覆盖第 8 分钟齐套一次送、与第 2/8 分钟分次送两条过程，并断言 480 秒 < 900 秒送齐；
`test_batch_held_released_when_last_pending_item_withdrawn` 回归验证：齐套暂存的快菜在慢菜被撤行后必须放行，不产生死锁。

---

## 7. 主要 API 一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` | 员工登录发令牌 |
| GET/POST | `/api/clock`、`/api/clock/advance` | 读取/推进模拟时钟（推进时自动做好 + 超时处置） |
| GET | `/api/dishes` | 菜单与实时可售/预留/耗用 |
| POST | `/api/sessions` | 开桌次（生成独立桌次号） |
| POST | `/api/sessions/{id}/confirm` | 顾客确认→预留+生成工作项（支持 `Idempotency-Key`） |
| POST/PATCH | `/api/lines/{id}/cancel`、`/api/lines/{id}` | 未开做退单 / 减份改单 |
| POST | `/api/lines/{id}/withdraw` | 经理撤行（已开做转处置） |
| GET/POST | `/api/kitchen/board`、`/api/kitchen/start`、`/api/kitchen/complete` | 本工位厨房屏与开做/做好 |
| GET/POST | `/api/runner/board`、`/api/runner/handover`、`/api/runner/serve` | 传菜屏与份级接手/送达 |
| GET/POST | `/api/disposals`、`/api/disposals/{id}/confirm` | 处置事项与经理确认 |
| GET | `/api/events` | 全量事件流（审计） |
| POST | `/api/sessions/{id}/close` | 全部轮次结束后关桌结账 |

写操作均接受可选 `Idempotency-Key` 请求头；服务端对工作项状态机再做一次去重，双保险保证重传不产生重复效果。
