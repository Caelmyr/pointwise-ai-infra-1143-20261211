# 1143 刻线短时稳态校准与赶档签出验收

本文件记录 `gsb_solo_1143_1` 的修复口径、确切数值与复跑命令。所有计算只用
Python 3.11 标准库，分数全程使用 `fractions.Fraction`，不做浮点判定。

## 1. 短时稳态校准度量（修复核心）

旧 `signal/noise.eligibility` 把一条校准带的全部读数围绕总均值求方差，并且
**完全不看跨度**。任务两卷的八格序列总体均值都是 `1`、总体方差都是 `1`，
旧口径因此把两卷、两档判成完全相同——这正是“均值方差一样、窄档不可互换”
的缺陷。

新口径（`signal/noise.py` 的 `triplet_values / window_statistics / eligibility`）：

1. 校准条每格都有实物坐标（登记的 `first..last` 整数格号）。按当前**最新有效
   修订**归并；同格最高修订出现多个不同读数判 `conflicting`，遮挡格不产生读数，
   二者都把连续段截断，**缺格和冲突不能拼接**。
2. 对每个允许跨度 `w`，在每条实物带的每个连续有效段内，从每个可用起格 `s`
   枚举相邻三段，每段恰为 `w` 个连续格，三段等长、互不重叠，共占 `3w` 格。
   相邻起格相差一格，窗口允许重叠，每个有效窗口等权。
3. 左、右两段均值记为 `L、R`，其物理坐标取各自段中心；两点确定基准直线。
   中段均值 `M` 在中段中心 `cM` 处相对该直线的距离为
   `d = M - line(cM)`。三段中心等距，`cM` 恰为左右中心中点，故
   `line(cM) = (L+R)/2`（实现仍按坐标精确插值）。
4. 该卷该档的短时抖动为全部有效窗口的平均平方距离
   `jitter = mean(d²)`；`support` 即有效窗口总数（跨该卷所有实物带汇总，
   每窗口等权）。
5. 判定：窗口数为 `0` → `missing-support`；窗口数少于班次 `minimum` →
   `insufficient-support`（统计不足按支持不足）；否则 `jitter <= threshold`
   为 `ready`，反之为 `too-unstable`。

线性慢漂 `g(x)=a·x+b` 叠加在整条带上时，每段均值整体平移 `a·中心+b`，
基准线随之平移，`d` 逐窗口严格不变，因此抖动值、判定与窗口数都不变
（证据指纹会因修订读数变化而改变，这是预期）。重排页顺序、重切页边界、
同页重送都归并到同一份最新有效证据，证据指纹与指标均不变。

### 任务数据的确切结果

校准数据：`rush = [0,0,0,0,2,2,2,2]`，
`refurb = [0,2,0,2,0,2,0,2]`；跨度 `[1,2]`，上限 `1`，最少 `2` 个窗口。

| 卷 | 跨度 | 有效窗口数 | 各窗口 `d` | 抖动 `mean(d²)` | 判定 | 许可理由 |
|---|---:|---:|---|---:|---|---|
| reel-rush | 1 | 6 | `0,0,-1,1,0,0` | **`1/3`** | 合格 | `ready`（`1/3 ≤ 1`，6 ≥ 2） |
| reel-refurb | 1 | 6 | `2,-2,2,-2,2,-2` | **`4`** | 不合格 | `too-unstable`（`4 > 1`） |
| reel-rush | 2 | 3 | `-1,0,1` | **`2/3`** | 合格 | `ready`（`2/3 ≤ 1`，3 ≥ 2） |
| reel-refurb | 2 | 3 | `0,0,0` | **`0`** | 合格 | `ready`（两段各跨一 0 一 2，段均值恒为 1） |

因此窄档（跨度 1）下只有 `reel-rush` 获准；宽档（跨度 2）两卷都获准。
查看逐窗口确切值：

```sh
PYTHONPATH=src python3 -m scribegauge --room work/proof triplets greenroom reel-rush 1
```

## 2. 值班策略选择与同一排程对照

班次 `duty1143`（`examples/acceptance/duty-layout.json`）：两件初始格都是 `1`；
急件 `rush` 格 `1` 封档（`due=1`，封档格本身可用），修复卷 `refurb` 格 `4`
封档（`due=4`）。同一班只装一个跨度，整班共用，由许可的
`UNIQUE(stream,name)` 与护照指纹强制；重复 `issue` 另一档返回 CLI 2 /
HTTP 422。

采用 **`urgent-first` 值班策略（选跨度 1，窄档）**，实现于
`src/scribegauge/release/duty.py` 与 CLI `duty-plan` / `duty-issue`：
先覆盖最早封档的急件，再最大化可交件数，平局优先更窄档（窗口更短、与实际
窄档生产一致）。

同一排程下两档对照（`duty-plan duty1143` 的 `comparison`）：

| 策略 | 许可卷 | rush 窗口/时限 | refurb 窗口/时限 | 可交成品 |
|---|---|---|---|---|
| **选跨度 1（采用）** | `reel-rush` | `[1,1]`，末格 1 = 封档格，**可签**；格 1 边/基准头 `10/3` 同闪拍 → 偏差 **`7`** | 校准 `4 > 上限`，`unqualified-reel`，不得签出 | **rush 1 件（当天展柜急件保住）** |
| 另一档跨度 2（对照） | 两卷 | `[1,2]`，末格 2 越过封档格 1 → `deadline-passed`，**过档不得签出** | `[1,2]` 合时限；格1 `10/3`、格2 `18/5` 各自同闪拍 → 每格差 `7、13`，平均 **`10`** | **refurb 1 件（回补库存可保住）** |

两档在该排程各保一件，但优先级是当天赶展柜的 `rush`，且窄档正是两卷短时
稳定性不可互换的档位，故日常签发走跨度 1。显式档位命令
`issue <shift> 2`、`candidate <shift> 2`、`schedule-fit`、`band` 等
原样保留，仍可用于验机与对照（`candidate` 只生成不落库的 prospective
护照）。

## 3. 印台闪拍配对（修复签出链）

`optical/frames.extract` 现在对当前窗口**每一格**要求：边头与基准头读数都
存在（两个独立来源 `edge-head` / `datum-head`，录入时校验 source），且两头
来自该作业该格的**同一闪拍**（最新有效修订下 `flash` 相等；同最高修订冲突
仍按既有规则丢头）。任一格闪拍不同 → 签出回执状态 `flash-mismatch` 并附
`ticks/pairs` 挂起；缺头 → `missing-capture`。签出值为
`mean(edge_reading - datum_reading)`，不再仅凭坐标相同把两条记录配成一对。

独立验收（`flash-acceptance`，专用班次 `flash-1143`、跨度 1 护照）：

1. 格 1 先交两条不同闪拍的光头记录：edge `10` @ `shot-edge-a`、
   datum `3` @ `shot-datum-b`（各自独立 ref）；
2. 请求号 `flash-hold` 签出 → 可读挂起 `flash-mismatch`（`ticks:[1]`），
   不记成品（`totals.marks=0`）；
3. 重送 `flash-hold` → 原样返回历史挂起回执（`CounterDesk.act` 按
   `(stream,ref)` 幂等）；
4. 以新修订 v2 补齐 datum 为同一闪拍 `shot-edge-a`（读数 `3`），换请求号
   `flash-sealed` 签出 → `sealed`，偏移确切 **`7`**，两头 flash 均为
   `shot-edge-a`；
5. 旧请求号读回仍是 `flash-mismatch`；`verify-slip flash-sealed` 一致且
   格号连续。

## 4. 合法现场变化：gap 后移、停机重开、挂起与续办

`gap-acceptance`（班次 `gap-1143`，两件 `due=4`，同一张核准跨度 2 护照，
两卷均合格：rush `2/3`/3 窗、refurb `0`/3 窗）按下列顺序执行并由程序逐项
断言：

1. 先实际签出急件 `rush`：格 1 `10/3`（闪拍 `gap-rush-f1`）、格 2
   `18/5`（闪拍 `gap-rush-f2`），每格两头同闪拍 → 请求 `gap-rush-seal`
   回执 `sealed`，窗口 `[1,2]`，偏移 **`10`**，回执 `carriage=0`。
2. `refurb` 已取得格 1、2 的匹配读数（各作业自己的读数流，闪拍
   `gap-refurb-f1/f2`；数值同为 `10/3`、`18/5`）。
3. 登记 `gap` 补一格（请求 `gap-carriage`，`count=1`）→ `gap-set`，
   `offset=1`。修复 `dispatch/physical.turn` 此前忽略 offset 的缺陷：
   未签件窗口起点随进纸后移一格，`turn(task,w,offset)=extent(task,w,offset)`；
   封档时限 `due=4` 不变。refurb 新窗口为 `[2,3]`（末格 3 ≤ 4，仍可签）。
   已签 rush 的窗口冻结在旧回执 `[1,2]`，不随进纸迁移（`window()` 对已签
   作业读原回执）。
4. 用新的 `CounterDesk` 实例打开同一 SQLite 记录流模拟停机重开：
   `state.offset=1`、`gap_ref=gap-carriage`、`sealed.rush=gap-rush-seal`。
5. **格 3 来件前**先请求一次 `gap-refurb-pending`：窗口 `[2,3]` 中格 2
   已有匹配读数、格 3 缺头 → 挂起 `missing-capture`，`missing:[3]`，
   窗口 `{first:2,last:3,due:4,fits:true}`，回执 `carriage=1`；读回与
   重送均为同一份历史挂起。
6. 格 3 两头分别录入 edge `22`、datum `5`，同一闪拍 `gap-refurb-f3`；
   换请求号 `gap-refurb-continue` 续办 → 新窗口 `[2,3]` 复用已取得且归属、
   闪拍仍正确的格 2（`18-5=13`）与新格 3（`22-5=17`），平均偏移
   **`15`**，`marks` 格号 `[2,3]`，`verify-slip` 一致连续。
7. 工位回执核对：原跨度 2 护照（档案房与工位房指纹、导出 ticket 一致）、
   已签 rush 原回执（偏移 10、窗口 [1,2]、carriage 0）、gap 回执、
   挂起请求历史结果、最终 `state.sealed={rush:gap-rush-seal,
   refurb:gap-refurb-continue}`；`totals.outcomes=
   {sealed:2,gap-set:1,missing-capture:1}`、`marks=4`；
   `consumed` 格号 `{rush:[1,2],refurb:[2,3]}`；
   `hold_history refurb` 仅 `gap-refurb-pending`。

## 5. 复跑命令

### 全部测试（原有 50 个 + 新增 20 个，共 70）

```sh
cd /workspace
PYTHONPATH=src python3 -B -m unittest discover -s tests -p 'test_*.py'
```

新增测试文件：

- `tests/test_short_time_calibration.py`（13 个）：任务数据确切值与窗口
  几何/距离、阈值分数边界、重排/重切/重送不变、单带线性慢漂不变、
  遮挡/同修订冲突截断窗口、最少窗口支持不足、多实物带等权汇总、
  未知跨度拒绝、`eligibility` 边界。
- `tests/test_chain_acceptance.py`（7 个）：duty 策略与同排程对照、
  闪拍异拍挂起/补齐/换号/历史重放、HTTP 暴露挂起、gap 停机重开全序列、
  经 HTTP 的 gap+挂起+续办、CLI `acceptance`/`duty-plan`/`triplets`
  与 HTTP `/duty`、`/audit`。

### 一键复跑（测试 + 自检验收门 + 双账房 CLI 链）

```sh
cd /workspace
./scripts/replay_1143.sh
```

### 单独运行三个验收场景（输出为带全部回执的 JSON，断言失败返回 2）

```sh
./run --room work/acceptance acceptance          # 三场景合并门（可重复运行，结果一致）
./run --room work/acceptance duty-acceptance    # 策略选择与对照
./run --room work/acceptance flash-acceptance    # 闪拍配对
./run --room work/acceptance gap-acceptance     # gap 现场变化
```

### 手工双账房 CLI 链（示例数据在 `examples/acceptance/`）

```sh
rm -rf work/a-proof work/a-station work/pass-1143.json
./run --room work/a-proof register examples/acceptance/duty-layout.json
./run --room work/a-proof take duty1143 examples/acceptance/duty-rush-cal.json
./run --room work/a-proof take duty1143 examples/acceptance/duty-refurb-cal.json
./run --room work/a-proof duty-plan duty1143
./run --room work/a-proof duty-issue duty1143
./run --room work/a-proof export duty1143 work/pass-1143.json
./run --room work/a-station install work/pass-1143.json
./run --room work/a-station capture duty1143 edge-1 examples/acceptance/duty-rush-edge-1.json
./run --room work/a-station capture duty1143 datum-1 examples/acceptance/duty-rush-datum-1.json
./run --room work/a-station seal examples/acceptance/duty-rush-seal.json
./run --room work/a-station verify-slip duty1143 duty-rush-seal
```

### HTTP（保留 `POST /seal`、`POST /gap`、`POST /capture` 与查询路由）

```sh
./run --room work/a-station serve --port 23342
curl -s http://127.0.0.1:23342/healthz
curl -s http://127.0.0.1:23342/duty/duty1143            # 新增：值班策略对照
curl -s http://127.0.0.1:23342/passport/duty1143
curl -s http://127.0.0.1:23342/receipt/duty1143/duty-rush-seal
curl -s -X POST http://127.0.0.1:23342/seal -H 'Content-Type: application/json' \
  -d '{"shift":"duty1143","ref":"duty-rush-seal","job":"rush"}'   # 重送返回历史回执
```

输入错误 CLI 返回 2、HTTP 返回 422 的既有约定不变。

## 6. 保留项

- 全部既有命令（`register/take/audit/band/issue/export/install/capture/seal/
  gap/demo/fault-replay/gap-demo/review-demo/bench/...`）、HTTP 路由与
  错误码、版房档案账房与工位账房双 SQLite 记录流、普通演练
  （`demo`、`refusal`、`carriage_demo`、`head_repair_demo`、
  `schedule_demo`、`metrics`、`transport_demo`）行为与 50 个原测试全部
  保持通过。
- 仅使用 Python 3.11 标准库；未新增第三方依赖。
