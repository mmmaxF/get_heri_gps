# ATEMスーパー

## 役割

`atem-output` は `reverse-geocoder` から受け取った文字列をPNG化し、ATEMへ送ります。

```text
reverse-geocoder
  ↓ POST /api/position
atem-output
  ↓ latest.png生成
  ↓ worker threadでATEMへ送信
ATEM Media Pool / Media Player / DSK
```

## 現在地行

標準表示:

```text
YTV ＜HH:MM＞ ＜現在地住所＞ 上空
```

設定は `reverse_geocoder/.env` と `atem_output/.env` の両方にあります。

```env
ATEM_TEXT_TEMPLATE={atem_header} {address_label} 上空
ATEM_TEXT_HEADER_ENABLED=1
ATEM_TEXT_HEADER_TEMPLATE={atem_station} {atem_time}
ATEM_TEXT_STATION_ENABLED=1
ATEM_TEXT_STATION_TEMPLATE=YTV
ATEM_TEXT_TIME_ENABLED=1
ATEM_TEXT_TIME_TEMPLATE={hhmm}
```

`YTV` を消す:

```env
ATEM_TEXT_STATION_ENABLED=0
```

時刻を消す:

```env
ATEM_TEXT_TIME_ENABLED=0
```

## 撮影位置行

標準表示:

```text
YTV ＜HH:MM＞ ＜撮影位置住所＞ 撮影
```

設定:

```env
ATEM_CAPTURE_LINE_ENABLED=1
ATEM_CAPTURE_STATION_ENABLED=1
ATEM_CAPTURE_TIME_ENABLED=1
ATEM_CAPTURE_HEADER_TEMPLATE={atem_capture_station} {atem_capture_time}
ATEM_CAPTURE_LINE_TEMPLATE={atem_capture_header} {capture_address_label} 撮影
```

撮影位置行を消す:

```env
ATEM_CAPTURE_LINE_ENABLED=0
```

撮影位置行だけ `YTV` を消す:

```env
ATEM_CAPTURE_STATION_ENABLED=0
```

撮影位置行だけ時刻を消す:

```env
ATEM_CAPTURE_TIME_ENABLED=0
```

## 撮影位置不明

撮影位置の逆ジオコードに失敗した場合の表示です。

```env
ATEM_CAPTURE_LINE_SHOW_ON_UNKNOWN=1
ATEM_CAPTURE_LINE_UNKNOWN_LABEL=撮影位置不明
```

表示例:

```text
YTV 16:10 大阪府堺市 上空
YTV 16:10 撮影位置不明 撮影
```

不明時に2行目を出さない:

```env
ATEM_CAPTURE_LINE_SHOW_ON_UNKNOWN=0
```

## 撮影位置計算

`reverse_geocoder/.env` で制御します。

```env
CAPTURE_LOCATION_ENABLED=1
CAPTURE_CAMERA_HEADING_BCD_OFFSET=31
CAPTURE_CAMERA_HEADING_SCALE=0.1
CAPTURE_CAMERA_TILT_BCD_OFFSET=29
CAPTURE_CAMERA_TILT_SCALE=0.01
CAPTURE_TILT_MIN_DEGREES=1.0
CAPTURE_MAX_DISTANCE_METERS=10000
```

現状はSDI 4chの未解析ペイロードからの仮推定です。  
撮影位置は以下で求めています。

```text
ヘリ緯度経度 + 高度 + カメラ方位 + チルト角
↓
地表交点を計算
↓
逆ジオコード
```

## PNG描画位置

`atem_output/.env`:

```env
POSITION_X=1850
POSITION_Y=50
POSITION_ANCHOR=top_right
TEXT_ALIGN=right
FONT_SIZE=27
FONT_PATH=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
TEXT_STROKE_WIDTH=2
TEXT_STROKE_COLOR=0,0,0,255
MATTE_ENABLED=0
```

下へずらす場合:

```env
POSITION_Y=100
```

## ATEM送信

`atem_output/.env`:

```env
ATEM_ENABLED=1
ATEM_HOST=192.168.11.65
ATEM_MEDIA_POOL_SLOT=1
ATEM_MEDIA_PLAYER=1
ATEM_DSK=1
ATEM_FILL_SOURCE=3010
ATEM_KEY_SOURCE=3011
ATEM_ON_AIR=1
ATEM_UPLOAD_COMPRESS=1
ATEM_PERSISTENT_CONNECTION=0
ATEM_ASYNC_UPLOAD=1
```

`ATEM_ASYNC_UPLOAD=1` の場合、HTTP APIはPNG生成とジョブ投入だけ行い、ATEM送信はworker threadが行います。未送信の古いPNGは削除し、最新だけ送ります。

`ATEM_PERSISTENT_CONNECTION=0` の場合、ATEM送信は毎回タイムアウト付きのサブプロセスで実行します。少し遅くなりますが、ATEM通信が固着しても送信プロセスだけが終了し、workerが戻りやすくなります。

## スーパー送信の記録

送信・表示消去の試行結果を、ログの `flow=atem super_result` と
`atem_output/output/super_events.YYYY-MM-DD.csv` に記録します（日付は日本時間）。
GPS/地名CSVとは別の送信結果CSVです。非同期のATEM送信が完了した時点で追記します。

記録にはスーパーの全文、元データの時刻 `source_time`、記録時刻 `recorded_at`、
送信前後の `dsk_on_air_before` / `dsk_on_air`、要求したON/OFF、
`upload_completed`、`display_state_confirmed`、送信結果、エラーが含まれます。
元データの時刻は受信側が付けた時刻で、収録素材の撮影時刻ではありません。
CSVの `True` はON、`False` はOFF、空欄は取得できなかった状態です。
`display_state_confirmed=False` は期待する表示状態を確認できなかったことを示します。

画像のアップロード後、Media Player / Fill / Key / DSK命令と応答要求を送り、
応答を受けて期待する状態になった場合にのみ送信成功とします。
DSKがすでに要求する状態でも、応答前に送信プロセスを終了しません。
記録は各送信時の状態であり、その後の手動操作を常時監視するものではありません。
実映像に文字が見えることまで保証するものではありません。

## 反映

```bash
docker compose up -d --build reverse-geocoder atem-output
```

ATEM描画位置やIPだけなら:

```bash
docker compose up -d --build atem-output
```

確認:

```bash
curl -s http://127.0.0.1:8030/api/health | python3 -m json.tool
curl -s http://127.0.0.1:8030/api/latest | python3 -m json.tool
```
