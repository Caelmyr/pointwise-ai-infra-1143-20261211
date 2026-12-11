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

HTTP 支持 `POST /seal`、`POST /gap`，以及 `POST /capture`，最后一个需要 `shift, ref, reading`，其中 `reading` 是完整读头记录。查询用 `/healthz`、`/passport/greenroom`、`/station/greenroom`、`/window/greenroom/rush` 或 `/receipt/greenroom/first`。

详见[数据契约](docs/SPEC.md)和[工程结构](docs/DESIGN.md)。

## 可选 Docker Compose

```sh
docker compose up -d --build
docker compose logs app
docker compose down
```
