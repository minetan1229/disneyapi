# disneyapi

東京ディズニーランド（`tdl`）・東京ディズニーシー（`tds`）の **待ち時間・推移グラフ・DPA販売状況・昨日のDPA売り切れ時間・舞浜の天気・待ち時間予測・混雑度スコア＆狙い目ランキング・営業時間＆休止情報・シングルライダー比較・シス調検知＆Webhook通知・曜日×時間帯ヒートマップ** をシンプルに叩ける FastAPI 製 REST API です。

APIキー不要の公開データソース（[ThemeParks.wiki API](https://www.themeparks.wiki/api) / [Open-Meteo API](https://open-meteo.com/)）を利用し、起動中はバックグラウンドで5分ごとにSQLiteへ自動記録します。

## 主なエンドポイント一覧

| カテゴリ | エンドポイント | 説明 |
| --- | --- | --- |
| 待ち時間 | `GET /api/v1/parks/{park}/wait-times` | 現在の待ち時間一覧（並び替え・運営中絞込） |
| グラフ | `GET /api/v1/parks/{park}/wait-times/history` | 指定日の待ち時間時系列JSON |
| グラフ | `GET /api/v1/parks/{park}/wait-times/graph.png` | 待ち時間推移グラフPNG |
| DPA | `GET /api/v1/parks/{park}/dpa` | 現在のDPA販売状況・価格 |
| DPA | `GET /api/v1/dpa/sold-out/yesterday` | 昨日のDPA売り切れ時間（なくなった時間） |
| DPA | `GET /api/v1/dpa/sold-out?date=YYYY-MM-DD` | 指定日のDPA売り切れ時間 |
| 天気 | `GET /api/v1/weather?days=3` | 舞浜（TDR）の現在天気・時間別/週間予報・パーク影響判定 |
| 予測 | `GET /api/v1/parks/{park}/predictions` | 天気・曜日・時間帯・履歴から予想される待ち時間 |
| 予測 | `GET /api/v1/parks/{park}/predictions/graph.png` | 予想待ち時間カーブPNG |
| 混雑度 | `GET /api/v1/parks/{park}/crowd` | パーク混雑度スコア（0〜100）＆今が狙い目ランキング |
| 営業・休止 | `GET /api/v1/parks/{park}/schedule` | 開園・閉園時間（短縮営業検知）、ショー時刻、休止/シス調一覧 |
| シングルライダー | `GET /api/v1/parks/{park}/single-rider` | シングルライダーと通常スタンバイの待ち時間差比較 |
| シス調履歴 | `GET /api/v1/parks/{park}/status/changes` | `OPERATING` ⇄ `DOWN` の履歴と現在の停止中一覧 |
| ヒートマップ | `GET /api/v1/parks/{park}/heatmap` | 曜日×時間帯の混雑ヒートマップJSON＆狙い目時間帯トップ5 |
| ヒートマップ | `GET /api/v1/parks/{park}/heatmap.png` | 曜日×時間帯ヒートマップPNG画像 |
| Webhook通知 | `POST /api/v1/alerts/rules` / `GET` / `DELETE` | シス調・再開・待ち時間低下・DPA再販のDiscord/Slack通知ルール管理 |
| Webhook確認 | `POST /api/v1/alerts/test` / `GET /api/v1/alerts/history` | Webhookテスト送信＆通知送信履歴 |
| 手動同期 | `POST /api/v1/collector/sync` | 最新データを今すぐ収集してDB保存＋アラート評価 |

## クイックスタート

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

または Docker で常時起動：

```bash
docker compose up -d --build
```

- ダッシュボードUI: `http://localhost:8000/`
- Swagger API Docs: `http://localhost:8000/docs`

## API 使用例（`curl`）

```bash
# 昨日のDPA売り切れ時間（TDSのみ）
curl "http://localhost:8000/api/v1/dpa/sold-out/yesterday?park=tds"

# パーク混雑度スコア(0-100)＆今が狙い目ランキング
curl "http://localhost:8000/api/v1/parks/tdl/crowd"

# 開園・閉園時間（短縮営業検知）と休止(リハブ)一覧
curl "http://localhost:8000/api/v1/parks/tdl/schedule?days=7"

# シングルライダー待ち時間比較（TDS）
curl "http://localhost:8000/api/v1/parks/tds/single-rider"

# シス調・再開の履歴
curl "http://localhost:8000/api/v1/parks/tds/status/changes"

# 曜日×時間帯ヒートマップをPNG保存
curl -o heatmap_tds.png "http://localhost:8000/api/v1/parks/tds/heatmap.png"

# Discordへシス調アラートを登録
curl -X POST "http://localhost:8000/api/v1/alerts/rules" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "TDSシス調通知",
    "park_code": "tds",
    "rule_type": "down_alert",
    "webhook_url": "https://discord.com/api/webhooks/...",
    "webhook_type": "discord",
    "cooldown_minutes": 15
  }'
```

## テスト実行

```bash
pytest -v
```

## クレジット・データ出典

- 待ち時間・DPA・営業スケジュール: Powered by [ThemeParks.wiki](https://www.themeparks.wiki/api)
- 天気・予報情報: Weather data by [Open-Meteo.com](https://open-meteo.com/)
