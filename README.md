# disneyapi

東京ディズニーランド（`tdl`）・東京ディズニーシー（`tds`）の **待ち時間・推移グラフ・DPA販売状況・昨日のDPA売り切れ時間・舞浜の天気・天気×履歴ベースの待ち時間予測** をシンプルに叩ける FastAPI 製 REST API です。

APIキー不要の公開データソース（[ThemeParks.wiki API](https://www.themeparks.wiki/api) / [Open-Meteo API](https://open-meteo.com/)）を利用し、起動中はバックグラウンドで5分ごとにSQLiteへ自動記録します。

## 主な機能

- **リアルタイム待ち時間取得**: `GET /api/v1/parks/{park}/wait-times`
- **待ち時間推移グラフ（JSON & PNG画像）**:
  - `GET /api/v1/parks/{park}/wait-times/history`
  - `GET /api/v1/parks/{park}/wait-times/graph.png`
- **現在のDPA（ディズニー・プレミアアクセス）状況**: `GET /api/v1/parks/{park}/dpa`
- **昨日のDPA売り切れ時間（なくなった時間）**:
  - `GET /api/v1/dpa/sold-out/yesterday`（`?park=tdl` / `?park=tds` で絞込可能）
  - `GET /api/v1/dpa/sold-out?date=YYYY-MM-DD`
  - ポーリング時に `AVAILABLE` → `FINISHED` への遷移時刻（JST）および再販（キャンセル拾い）時刻を自動記録します。
- **舞浜（TDR）の天気・予報・パーク影響判定**: `GET /api/v1/weather`
- **天気・曜日・時間帯・過去履歴からの予想待ち時間（JSON & PNGグラフ）**:
  - `GET /api/v1/parks/{park}/predictions`
  - `GET /api/v1/parks/{park}/predictions/graph.png`
- **簡易ダッシュボード & Swagger UI**:
  - `http://localhost:8000/`（グラフ・DPA・天気・予測を一覧表示）
  - `http://localhost:8000/docs`（Swagger UI）

## クイックスタート

### 1. ローカル起動（Python 3.11+）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Docker で常時起動（昨日のDPA売り切れ時刻を記録したい場合に推奨）

```bash
docker compose up -d --build
```

### 3. すぐにグラフや「昨日のDPA売り切れ時間」を試したい場合（任意）

起動直後は前日の収集ログが空のため、動作確認用にサンプル履歴を投入できます：

```bash
python3 scripts/seed_demo.py --db data/disneyapi.db
```

## API 使用例（`curl`）

```bash
# 東京ディズニーランドの現在の待ち時間（運営中のみ・長い順）
curl "http://localhost:8000/api/v1/parks/tdl/wait-times?operating_only=true"

# 東京ディズニーシーの現在のDPA状況
curl "http://localhost:8000/api/v1/parks/tds/dpa"

# 昨日のDPA売り切れ時間（両パーク）
curl "http://localhost:8000/api/v1/dpa/sold-out/yesterday"

# 昨日のDPA売り切れ時間（TDSのみ）
curl "http://localhost:8000/api/v1/dpa/sold-out/yesterday?park=tds"

# 舞浜の天気・予報（3日分）
curl "http://localhost:8000/api/v1/weather?days=3"

# 本日13時の予想待ち時間（天気・曜日補正込み）
curl "http://localhost:8000/api/v1/parks/tds/predictions?hour=13&top_n=10"

# 待ち時間推移グラフをPNG保存
curl -o wait_graph.png "http://localhost:8000/api/v1/parks/tdl/wait-times/graph.png?top_n=6"

# 予想待ち時間カーブをPNG保存
curl -o pred_graph.png "http://localhost:8000/api/v1/parks/tds/predictions/graph.png?top_n=5"

# 今すぐ最新データを手動収集してSQLiteに保存
curl -X POST "http://localhost:8000/api/v1/collector/sync"
```

## 環境変数

| 変数名 | デフォルト値 | 説明 |
| --- | --- | --- |
| `DISNEYAPI_DB_PATH` | `data/disneyapi.db` | SQLite保存先 |
| `DISNEYAPI_POLL_INTERVAL_SECONDS` | `300` | バックグラウンド収集間隔（秒） |
| `DISNEYAPI_ENABLE_SCHEDULER` | `true` | 起動時の自動ポーリング有効/無効 |
| `DISNEYAPI_CACHE_TTL_SECONDS` | `60` | ライブ待ち時間APIキャッシュ秒数 |
| `DISNEYAPI_WEATHER_CACHE_TTL_SECONDS` | `600` | 天気APIキャッシュ秒数 |

## テスト実行

```bash
pytest -v
```

## GitHub への反映方法

```bash
git init
git add .
git commit -m "feat: implement disneyapi (wait times, graphs, DPA sold-out tracking, weather, predictions)"
git branch -M main
git remote add origin https://github.com/minetan1229/disneyapi.git
git push -u origin main
```

## クレジット・データ出典

- 待ち時間・DPA情報: Powered by [ThemeParks.wiki](https://www.themeparks.wiki/api)
- 天気・予報情報: Weather data by [Open-Meteo.com](https://open-meteo.com/)
