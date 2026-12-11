# ScribeGauge 刻线出件台

## 本机 Python 3.11

```sh
PYTHONPATH=src python3 -B -m unittest discover -s tests -p 'test_*.py'
PYTHONPATH=src python3 -m scribegauge --room work/demo demo
./run --room work/fault fault-replay
./run --room work/review review-demo
./run --room work/bench bench 20
```

普通演练在版房归档校准条，独立工位安装许可，接收实物读数并签出刻线成品。故障回放在闪拍缺半时留下挂起回执，补齐后另号签出。

```sh
./run --room work/proof register examples/layout.json
./run --room work/proof take greenroom examples/rush.json
./run --room work/proof take greenroom examples/refurb.json
./run --room work/proof audit greenroom
./run --room work/proof issue greenroom 2
./run --room work/proof export greenroom work/pass.json
./run --room work/station install work/pass.json
./run --room work/station capture greenroom edge-one examples/rush-edge-1.json
./run --room work/station capture greenroom datum-one examples/rush-datum-1.json
./run --room work/station capture greenroom edge-two examples/rush-edge-2.json
./run --room work/station capture greenroom datum-two examples/rush-datum-2.json
./run --room work/station seal examples/seal.json
./run --room work/station serve --port 23342
```

HTTP 支持 `POST /seal`、`POST /gap`，以及 `POST /capture`，最后一个需要 `shift, ref, reading`，其中 `reading` 是完整读头记录。查询用 `/healthz`、`/passport/greenroom`、`/station/greenroom`、`/window/greenroom/rush` 或 `/receipt/greenroom/first`；新增只读 `/duty/<shift>` 返回值班跨度策略与同排程对照。

## 1143 短时稳态校准与赶档签出

校准改为相邻三段等长窗口的中段对基准直线距离的平均平方距离（按有效窗口等权，缺格/冲突截断不拼接，窗口数不足按支持不足）。任务数据的确切结果、`urgent-first` 选档对照、异闪拍挂起/补齐换号和 `gap` 停机重开续办，见[验收说明](docs/ACCEPTANCE-1143.md)。一键复跑（70 个测试 + 自检门 + 双账房 CLI 链）：

```sh
./scripts/replay_1143.sh
# 或单独运行自检验收门：
./run --room work/acceptance acceptance
```

新增命令：`duty-plan <shift>`、`duty-issue <shift>`（把策略选择做进日常签发，仍只发每班一张跨度许可）、`triplets <shift> <reel> <span>`（逐窗口确切值），以及 `duty-acceptance`、`flash-acceptance`、`gap-acceptance`。现有显式档位 `issue <shift> <span>` 与全部旧命令、HTTP、双账房和普通演练保持不变。

详见[数据契约](docs/SPEC.md)和[工程结构](docs/DESIGN.md)。

## 可选 Docker Compose

```sh
docker compose up -d --build
docker compose logs app
docker compose down
```
